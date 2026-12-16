import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getPublishedCourses } from '../lib/store'
import { getCompletedLessons } from '../lib/platformStore'
import { getWinningSamples, type WinningSample } from '../lib/sprintWorkspace'
import { useAuth } from '../context/AuthContext'
import type { Course } from '../data/mockData'
import {
  libraryResources,
  type LibraryResource,
} from '../data/resources'
import { ProgressBar } from '../components/ui'
import ResourcePreview from '../components/ResourcePreview'

type HubTab = 'courses' | 'resources' | 'samples'

function moduleCountFor(course: Course): number {
  if (course.lessons && course.lessons.length > 0) {
    return new Set(course.lessons.map((lesson) => lesson.moduleTitle)).size
  }
  return course.topics.length || 4
}

function lessonIdsFor(course: Course): string[] {
  if (course.lessons && course.lessons.length > 0) return course.lessons.map((l) => l.id)
  const topics = course.topics.length
    ? course.topics
    : ['Orientation', 'Core concepts', 'Applied practice', 'Capstone']
  return topics.map((_, index) => `${course.id}-lesson-${index}`)
}

function progressFor(course: Course, completed: string[]) {
  const ids = lessonIdsFor(course)
  const total = ids.length
  const done = ids.filter((id) => completed.includes(id)).length
  return {
    done,
    total,
    pct: total ? Math.round((done / total) * 100) : 0,
    started: done > 0,
  }
}

export default function CoursesPage() {
  const { user } = useAuth()
  const [tab, setTab] = useState<HubTab>('courses')
  const [query, setQuery] = useState('')
  const [courses, setCourses] = useState<Course[]>([])
  const [completed, setCompleted] = useState<string[]>([])
  const [preview, setPreview] = useState<LibraryResource | null>(null)
  const [samples, setSamples] = useState<WinningSample[]>([])

  useEffect(() => {
    getPublishedCourses().then(setCourses)
    getWinningSamples(false).then(setSamples).catch(() => setSamples([]))
  }, [])
  useEffect(() => {
    if (user) setCompleted(getCompletedLessons(user.id))
  }, [user])

  const q = query.trim().toLowerCase()

  const visibleCourses = useMemo(
    () =>
      courses.filter(
        (course) =>
          !q ||
          course.title.toLowerCase().includes(q) ||
          course.description.toLowerCase().includes(q) ||
          course.topics.some((topic) => topic.toLowerCase().includes(q)),
      ),
    [courses, q],
  )

  const visibleResources = useMemo(
    () =>
      libraryResources.filter((resource) => {
        const matchesQuery =
          !q ||
          resource.title.toLowerCase().includes(q) ||
          resource.blurb.toLowerCase().includes(q) ||
          resource.category.toLowerCase().includes(q)
        return matchesQuery
      }),
    [q],
  )

  const inProgress = courses.find((course) => {
    const progress = progressFor(course, completed)
    return progress.started && progress.done < progress.total
  })
  const heroProgress = inProgress ? progressFor(inProgress, completed) : null
  const nextLessonTitle = (() => {
    if (!inProgress) return ''
    const explicit = inProgress.lessons?.find((lesson) => !completed.includes(lesson.id))
    if (explicit) return explicit.title
    const topics = inProgress.topics.length
      ? inProgress.topics
      : ['Orientation', 'Core concepts', 'Applied practice', 'Capstone']
    return topics[heroProgress?.done ?? 0] ?? ''
  })()

  return (
    <div className="mx-auto flex w-full max-w-[1120px] flex-col gap-8 pb-10">
      <header className="flex flex-col gap-5 pt-2">
        <div>
          <h1 className="text-[30px] font-bold leading-9 tracking-[-0.03em] text-on-surface">Resource Hub</h1>
          <p className="mt-1.5 max-w-[62ch] text-[13px] leading-6 text-on-surface-variant">
            Courses to work through, and practical downloads — templates, examples and guides —
            to use alongside them.
          </p>
        </div>

        <div className="relative max-w-xl">
          <span
            className="pointer-events-none absolute inset-y-0 left-3.5 flex items-center text-on-surface-variant/70"
            aria-hidden="true"
          >
            <span className="material-symbols-outlined text-[19px]">search</span>
          </span>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search courses and resources"
            className="h-10 w-full rounded-md border border-line bg-surface-container-lowest pl-10 pr-4 text-[13px] text-on-surface transition-colors placeholder:text-on-surface-variant/60 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
          />
        </div>

        <div className="flex items-center gap-6 border-b border-line">
          {([
            { id: 'courses' as const, label: 'Courses', count: courses.length },
            { id: 'resources' as const, label: 'Resources', count: libraryResources.length },
            { id: 'samples' as const, label: 'Winning samples', count: samples.length },
          ]).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`-mb-px flex items-center gap-2 border-b-2 pb-2.5 text-[13px] font-semibold transition-colors ${
                tab === item.id
                  ? 'border-primary-container text-on-surface'
                  : 'border-transparent text-on-surface-variant hover:text-on-surface'
              }`}
            >
              {item.label}
              <span className="text-[11px] font-normal text-on-surface-variant tabular-nums">
                {item.count}
              </span>
            </button>
          ))}
        </div>
      </header>

      {tab === 'courses' ? (
        <div className="flex flex-col gap-8">
          {inProgress && heroProgress && (
            <section className="flex flex-col gap-4 border border-line bg-surface-container-lowest p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6">
              <div className="min-w-0">
                <p className="flex items-center gap-2 text-[11px] font-semibold text-primary-container">
                  <span className="h-1.5 w-1.5 rounded-full bg-primary-container" aria-hidden="true" />
                  Continue where you left off
                </p>
                <h2 className="mt-2 max-w-[28ch] text-[20px] font-bold leading-7 tracking-[-0.02em] text-on-surface">
                  {inProgress.title}
                </h2>
                <p className="mt-1 text-[12px] leading-5 text-on-surface-variant">
                  {heroProgress.done} of {heroProgress.total} lessons complete
                  {nextLessonTitle ? ` · Next: ${nextLessonTitle}` : ''}
                </p>
                <div className="mt-3 max-w-sm">
                  <ProgressBar value={heroProgress.pct} />
                </div>
              </div>
              <Link
                to={`/courses/${inProgress.id}`}
                className="flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-md bg-primary-container px-4 text-[13px] font-semibold text-white transition-opacity hover:opacity-95"
              >
                Continue course
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">arrow_forward</span>
              </Link>
            </section>
          )}

          <section className="flex flex-col gap-4">
            <div className="flex items-baseline justify-between gap-4">
              <h2 className="text-[20px] font-bold tracking-[-0.02em] text-on-surface">Explore courses</h2>
              <span className="text-[11px] text-on-surface-variant tabular-nums">
                {visibleCourses.length} {visibleCourses.length === 1 ? 'course' : 'courses'}
              </span>
            </div>

            {visibleCourses.length === 0 ? (
              <div className="border border-line bg-surface-container-lowest px-5 py-10 text-center">
                <p className="text-[15px] font-semibold text-on-surface">No courses match “{query}”</p>
                <p className="mt-1 text-[12px] text-on-surface-variant">
                  Try a different topic, or clear the search.
                </p>
                <button
                  type="button"
                  onClick={() => setQuery('')}
                  className="mt-3 text-[12px] font-semibold text-primary-container hover:text-primary"
                >
                  Clear search
                </button>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
                {visibleCourses.map((course) => {
                  const progress = progressFor(course, completed)
                  const finished = progress.started && progress.done >= progress.total
                  return (
                    <article
                      key={course.id}
                      className="group flex flex-col overflow-hidden rounded-2xl border border-line bg-surface-container-lowest transition-colors hover:border-outline-variant"
                    >
                      <div className={`relative h-36 overflow-hidden bg-gradient-to-br ${course.gradient}`}>
                        <div className="absolute inset-0 flex items-center justify-center">
                          <span
                            className="material-symbols-outlined text-[68px] text-white/25"
                            aria-hidden="true"
                            style={{ fontVariationSettings: "'FILL' 1" }}
                          >
                            {course.icon}
                          </span>
                        </div>
                        <span className="absolute left-4 top-4 rounded-full bg-white/90 px-2.5 py-1 text-[10px] font-bold text-on-primary-fixed-variant">
                          {moduleCountFor(course)} modules
                        </span>
                        <span className="absolute right-4 top-4 rounded-full bg-white/90 px-2.5 py-1 text-[10px] font-bold text-on-primary-fixed-variant">
                          {course.free ? '100% Free' : course.price ?? 'Paid'}
                        </span>
                      </div>

                      <div className="flex flex-1 flex-col p-5">
                        <h3 className="text-[18px] font-bold leading-6 tracking-[-0.01em] text-on-surface">
                          {course.title}
                        </h3>
                        <p className="mt-1.5 text-[12px] leading-5 text-on-surface-variant">
                          {course.description}
                        </p>

                        <div className="mt-3 flex flex-wrap gap-1.5">
                          {course.topics.map((topic) => (
                            <span
                              key={topic}
                              className="rounded-full bg-surface-container-low px-2.5 py-1 text-[10px] font-medium text-on-surface"
                            >
                              {topic}
                            </span>
                          ))}
                        </div>

                        <div className="mt-3 flex flex-wrap items-center gap-3 text-[11px] text-on-surface-variant">
                          {course.stats.map((stat) => (
                            <span key={stat.label} className="flex items-center gap-1">
                              <span className="material-symbols-outlined text-[15px] text-primary-container" aria-hidden="true">
                                {stat.icon}
                              </span>
                              {stat.label}
                            </span>
                          ))}
                        </div>

                        {progress.started && (
                          <div className="mt-4 flex flex-col gap-1.5">
                            <div className="flex items-center justify-between text-[11px]">
                              <span className="text-on-surface-variant">Progress</span>
                              <span className="font-semibold text-on-surface tabular-nums">
                                {progress.done}/{progress.total}
                              </span>
                            </div>
                            <ProgressBar value={progress.pct} />
                          </div>
                        )}

                        <div className="mt-auto pt-5">
                          <Link
                            to={`/courses/${course.id}`}
                            className="flex h-10 w-full items-center justify-center gap-1.5 rounded-xl bg-surface-container text-[12px] font-semibold text-primary-container transition-colors hover:bg-surface-container-high"
                          >
                            {finished ? 'Review course' : progress.started ? 'Continue course' : 'Open course'}
                            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                              arrow_forward
                            </span>
                          </Link>
                        </div>
                      </div>
                    </article>
                  )
                })}
              </div>
            )}
          </section>
        </div>
      ) : tab === 'samples' ? (
        <section className="flex flex-col gap-4">
          <div>
            <h2 className="text-[20px] font-bold tracking-[-0.02em] text-on-surface">Winning samples</h2>
            <p className="mt-1 max-w-[62ch] text-[12px] leading-5 text-on-surface-variant">
              Essays and statements shared by sprint students who were selected, reviewed before
              publishing. Use them to learn structure and voice — never copy them.
            </p>
          </div>
          {samples.length === 0 ? (
            <div className="border border-line bg-surface-container-lowest px-5 py-10 text-center">
              <p className="text-[15px] font-semibold text-on-surface">No winning samples published yet</p>
              <p className="mx-auto mt-1 max-w-[48ch] text-[12px] leading-5 text-on-surface-variant">
                When students report a selected outcome in a sprint, they can choose to share their
                essay. Mentors review each one before it appears here.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {samples.map((sample) => (
                <article key={sample.id} className="flex flex-col gap-3 border border-line bg-surface-container-lowest p-5">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h3 className="text-[17px] font-bold leading-6 text-on-surface">{sample.title}</h3>
                      <p className="mt-0.5 text-[11px] text-on-surface-variant">
                        {[sample.opportunityTitle, sample.field, sample.year ? String(sample.year) : null]
                          .filter(Boolean)
                          .join(' · ')}
                      </p>
                    </div>
                    <span className="shrink-0 rounded-full bg-secondary-container px-2.5 py-1 text-[10px] font-bold text-on-secondary-container">
                      Selected
                    </span>
                  </div>
                  <p className="whitespace-pre-line text-[12px] leading-6 text-on-surface-variant">
                    {sample.content}
                  </p>
                </article>
              ))}
            </div>
          )}
        </section>
      ) : (
        <section className="flex flex-col gap-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <h2 className="text-[20px] font-bold tracking-[-0.02em] text-on-surface">Resource library</h2>
              <p className="mt-1 max-w-[62ch] text-[12px] leading-5 text-on-surface-variant">
                Standalone downloads — resume templates, past essays and guides. Preview any
                resource first; free files download immediately. Paid packs are preview-only
                until checkout is enabled.
              </p>
            </div>
            <span className="shrink-0 text-[11px] text-on-surface-variant tabular-nums">
              {visibleResources.length} {visibleResources.length === 1 ? 'resource' : 'resources'}
            </span>
          </div>

          {visibleResources.length === 0 ? (
            <div className="border border-line bg-surface-container-lowest px-5 py-10 text-center">
              <p className="text-[15px] font-semibold text-on-surface">No resources match “{query}”</p>
              <p className="mt-1 text-[12px] text-on-surface-variant">
                Try a different search term.
              </p>
              <button
                type="button"
                onClick={() => setQuery('')}
                className="mt-3 text-[12px] font-semibold text-primary-container hover:text-primary"
              >
                Clear search
              </button>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {visibleResources.map((resource) => {
                const paid = typeof resource.price === 'number'
                return (
                  <button
                    key={resource.id}
                    type="button"
                    onClick={() => setPreview(resource)}
                    className="group flex flex-col border border-line bg-surface-container-lowest p-5 text-left transition-colors hover:border-outline-variant"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <p className="text-[11px] font-medium text-on-surface-variant">
                        {resource.category} · {resource.format}
                      </p>
                      <span className="rounded-full bg-secondary-container px-2.5 py-1 text-[10px] font-bold text-on-secondary-container">
                        {paid ? `$${resource.price}` : 'Free'}
                      </span>
                    </div>

                    <h3 className="mt-2 text-[18px] font-bold leading-6 tracking-[-0.01em] text-on-surface">
                      {resource.title}
                    </h3>
                    <p className="mt-1.5 line-clamp-2 text-[12px] leading-5 text-on-surface-variant">
                      {resource.blurb}
                    </p>

                    <span className="mt-auto flex items-center justify-between gap-3 pt-4">
                      <span className="text-[11px] text-on-surface-variant">{resource.pages}</span>
                      <span className="flex items-center gap-0.5 text-[12px] font-semibold text-primary-container transition-colors group-hover:text-primary">
                        Preview
                        <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
                          arrow_forward
                        </span>
                      </span>
                    </span>
                  </button>
                )
              })}
            </div>
          )}
        </section>
      )}

      {preview && <ResourcePreview resource={preview} onClose={() => setPreview(null)} />}
    </div>
  )
}
