import { lazy, Suspense, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation, useSearchParams } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import Header from './components/Header'
import Sidebar from './components/Sidebar'
import ProtectedRoute from './components/ProtectedRoute'
import PendingSaveRecovery from './components/PendingSaveRecovery'
import { isProductionMisconfigured } from './lib/supabase'
import { PLATFORM_HYDRATED_EVENT, refreshPlatformStore } from './lib/platformStore'
import { postAuthPath } from './lib/navigation'

// Route-level code splitting keeps the first paint small and lets the admin /
// mentor dashboards load only when they are opened.
const HomePage = lazy(() => import('./pages/HomePage'))
const LandingPage = lazy(() => import('./pages/LandingPage'))
const ServicesPage = lazy(() => import('./pages/ServicesPage'))
const SprintsPage = lazy(() => import('./pages/SprintsPage'))
const CoursesPage = lazy(() => import('./pages/CoursesPage'))
const CourseDetailPage = lazy(() => import('./pages/CourseDetailPage'))
const OpportunitiesPage = lazy(() => import('./pages/OpportunitiesPage'))
const OpportunityDetailPage = lazy(() => import('./pages/OpportunityDetailPage'))
const PublicOpportunitiesPage = lazy(() => import('./pages/PublicOpportunitiesPage'))
const PublicOpportunityDetailPage = lazy(() => import('./pages/PublicOpportunityDetailPage'))
const LoginPage = lazy(() => import('./pages/LoginPage'))
const SignupPage = lazy(() => import('./pages/SignupPage'))
const ResetPasswordPage = lazy(() => import('./pages/ResetPasswordPage'))
const ProfilePage = lazy(() => import('./pages/ProfilePage'))
const OnboardingPage = lazy(() => import('./pages/OnboardingPage'))
const SprintWorkspacePage = lazy(() => import('./pages/SprintWorkspacePage'))
const NotificationsPage = lazy(() => import('./pages/NotificationsPage'))
const AdminPage = lazy(() => import('./pages/AdminPage'))
const MentorPage = lazy(() => import('./pages/MentorPage'))

function LoadingScreen() {
  return (
    <div className="flex h-40 items-center justify-center">
      <span className="material-symbols-outlined animate-spin text-[28px] text-primary">
        progress_activity
      </span>
    </div>
  )
}

function FullPageLoading() {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-surface">
      <span className="material-symbols-outlined animate-spin text-[28px] text-primary">
        progress_activity
      </span>
    </div>
  )
}

/** Auth pages only render once the session has been checked. */
function GuestRoute({
  children,
  mode,
}: {
  children: React.ReactNode
  mode: 'login' | 'signup'
}) {
  const { user, loading } = useAuth()
  const [searchParams] = useSearchParams()
  if (loading) return <LoadingScreen />
  return user ? <Navigate to={postAuthPath(mode, searchParams.get('next'))} replace /> : <>{children}</>
}

/** Marketing site + auth pages for signed-out visitors. */
function AuthFrame({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-dvh bg-white px-4 pb-12 pt-8 md:px-8">
      <div className="mx-auto w-full max-w-[1120px]">{children}</div>
    </div>
  )
}

/** Reset scroll on route changes; hash deep links are handled by the target page. */
function PublicScrollReset() {
  const { pathname } = useLocation()
  useEffect(() => {
    if (window.location.hash) return
    window.scrollTo(0, 0)
  }, [pathname])
  return null
}

function PublicRoutes() {
  return (
    <>
      <PublicScrollReset />
      <Suspense fallback={<FullPageLoading />}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/opportunities" element={<PublicOpportunitiesPage />} />
        <Route path="/opportunities/:oppId" element={<PublicOpportunityDetailPage />} />
        <Route
          path="/login"
          element={
            <AuthFrame>
              <GuestRoute mode="login">
                <LoginPage />
              </GuestRoute>
            </AuthFrame>
          }
        />
        <Route
          path="/signup"
          element={
            <AuthFrame>
              <GuestRoute mode="signup">
                <SignupPage />
              </GuestRoute>
            </AuthFrame>
          }
        />
        <Route
          path="/reset-password"
          element={
            <AuthFrame>
              <ResetPasswordPage />
            </AuthFrame>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
    </>
  )
}

/** After auth success, the URL may still be /login or /signup; forward to `next`. */
function PostAuthRedirect({ mode }: { mode: 'login' | 'signup' }) {
  const [searchParams] = useSearchParams()
  return <Navigate to={postAuthPath(mode, searchParams.get('next'))} replace />
}

function AppShell() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [platformVersion, setPlatformVersion] = useState(0)
  const { user } = useAuth()

  // Platform tables hydrate in the background after auth; remount the current
  // route once so pages reading the synchronous local cache show fresh rows.
  useEffect(() => {
    const onHydrated = () => setPlatformVersion((version) => version + 1)
    window.addEventListener(PLATFORM_HYDRATED_EVENT, onHydrated)
    return () => window.removeEventListener(PLATFORM_HYDRATED_EVENT, onHydrated)
  }, [])

  // Keep cross-user state fresh (bookings, notifications, sprint decisions,
  // roster counts) without requiring a full reload.
  useEffect(() => {
    if (!user) return
    const refresh = () => {
      if (document.visibilityState === 'visible') {
        refreshPlatformStore(user.id).catch(() => undefined)
      }
    }
    const interval = window.setInterval(refresh, 45000)
    document.addEventListener('visibilitychange', refresh)
    window.addEventListener('focus', refresh)
    return () => {
      window.clearInterval(interval)
      document.removeEventListener('visibilitychange', refresh)
      window.removeEventListener('focus', refresh)
    }
  }, [user])

  return (
    <div className={`min-h-dvh bg-surface text-on-surface ${user ? 'md:pl-[276px]' : ''}`}>
      {user && <PendingSaveRecovery />}
      {user && <Header onOpenSidebar={() => setSidebarOpen(true)} />}
      {user && <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />}

      <main className={`px-4 pb-12 md:px-8 ${user ? 'pt-[70px] md:pt-10' : 'pt-8'}`}>
        <div className="mx-auto w-full max-w-[430px] md:max-w-[1120px]">
          <Suspense fallback={<LoadingScreen />}>
            <Routes key={platformVersion}>
              <Route path="/login" element={<PostAuthRedirect mode="login" />} />
              <Route path="/signup" element={<PostAuthRedirect mode="signup" />} />
              <Route path="/reset-password" element={<ResetPasswordPage />} />

              {/* Account routes */}
              <Route
                path="/profile"
                element={
                  <ProtectedRoute>
                    <ProfilePage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/onboarding"
                element={
                  <ProtectedRoute>
                    <OnboardingPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/notifications"
                element={
                  <ProtectedRoute>
                    <NotificationsPage />
                  </ProtectedRoute>
                }
              />

              {/* Role dashboards */}
              <Route
                path="/admin"
                element={
                  <ProtectedRoute adminOnly>
                    <AdminPage />
                  </ProtectedRoute>
                }
              />
              <Route
                path="/mentor"
                element={
                  <ProtectedRoute roles={['mentor', 'admin']}>
                    <MentorPage />
                  </ProtectedRoute>
                }
              />

              {/* Platform */}
              <Route path="/" element={<ProtectedRoute><HomePage /></ProtectedRoute>} />
              <Route path="/services" element={<ProtectedRoute><ServicesPage /></ProtectedRoute>} />
              <Route path="/sprints" element={<ProtectedRoute><SprintsPage /></ProtectedRoute>} />
              <Route path="/sprints/:sprintId" element={<ProtectedRoute><SprintWorkspacePage /></ProtectedRoute>} />
              <Route path="/courses" element={<ProtectedRoute><CoursesPage /></ProtectedRoute>} />
              <Route path="/courses/:courseId" element={<ProtectedRoute><CourseDetailPage /></ProtectedRoute>} />
              <Route path="/opportunities" element={<ProtectedRoute><OpportunitiesPage /></ProtectedRoute>} />
              <Route path="/opportunities/:oppId" element={<ProtectedRoute><OpportunityDetailPage /></ProtectedRoute>} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </div>
      </main>
    </div>
  )
}

function ConfigurationScreen() {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-surface px-4 py-10">
      <div className="w-full max-w-[520px] border border-line bg-surface-container-lowest p-6 sm:p-8">
        <div className="flex items-center gap-2.5">
          <img src="/eureka-logo.png" alt="" className="h-8 w-8 object-contain" />
          <span className="text-lg font-semibold tracking-tight text-primary">Eureka</span>
        </div>
        <h1 className="mt-6 text-[24px] font-bold leading-8 tracking-[-0.02em] text-on-surface">
          This deployment is missing its Supabase configuration
        </h1>
        <p className="mt-3 text-[13px] leading-6 text-on-surface-variant">
          The app was built without <code className="font-mono">VITE_SUPABASE_URL</code> and{' '}
          <code className="font-mono">VITE_SUPABASE_ANON_KEY</code>, so it cannot sign
          anyone in. Real accounts live in Supabase; the local demo fallback has no
          knowledge of them.
        </p>
        <div className="mt-5 border border-line bg-surface-container-low p-4">
          <p className="text-[12px] font-semibold text-on-surface">Fix on Vercel</p>
          <ol className="mt-2 list-decimal space-y-1 pl-4 text-[12px] leading-5 text-on-surface-variant">
            <li>Open the Vercel project for this URL.</li>
            <li>Go to Settings → Environment Variables.</li>
            <li>
              Add <code className="font-mono">VITE_SUPABASE_URL</code> and{' '}
              <code className="font-mono">VITE_SUPABASE_ANON_KEY</code> for Production
              and Preview.
            </li>
            <li>Save, then redeploy. Vite bakes these values in at build time.</li>
          </ol>
        </div>
        <p className="mt-4 text-[11px] leading-5 text-on-surface-variant">
          For an intentional offline demo only, set{' '}
          <code className="font-mono">VITE_ALLOW_MOCK_MODE=true</code>. Never use that
          for real accounts.
        </p>
        <a
          href="/login"
          className="mt-5 flex h-10 w-full items-center justify-center rounded-md bg-primary-container text-[13px] font-medium text-white transition-opacity hover:opacity-95"
        >
          Reload after setting the variables
        </a>
      </div>
    </div>
  )
}

function Root() {
  const { user, loading } = useAuth()
  if (loading) return <FullPageLoading />
  return user ? <AppShell /> : <PublicRoutes />
}

export default function App() {
  if (isProductionMisconfigured) return <ConfigurationScreen />
  return (
    <BrowserRouter>
      <AuthProvider>
        <Root />
      </AuthProvider>
    </BrowserRouter>
  )
}
