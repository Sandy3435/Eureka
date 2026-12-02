import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getPublishedCourses } from '../lib/store'
import { getCompletedLessons } from '../lib/platformStore'
import { useAuth } from '../context/AuthContext'
import type { Course, CourseResource } from '../data/mockData'
import { ProgressBar } from '../components/ui'

type HubTab = 'courses' | 'resources'

interface HubResource extends CourseResource {
  id: string
  course: Course
}

function progressFor(course: Course, completed: string[]) {
  const total = course.lessons?.length ?? course.modules
  const done = (course.lessons ?? []).filter((lesson) => completed.includes(lesson.id)).length
  return {
    done,
    total,
    pct: total ? Math.round((done / total) * 100) : 0,
    started: done > 0,
  }
}

function resourceMeta(label: string): { kind: string; icon: string } {
  const value = label.toLowerCase()
  if (value.includes('template')) return { kind: 'Template', icon: 'draft' }
  if (value.includes('checklist')) return { kind: 'Checklist', icon: 'checklist' }
  if (
    value.includes('worksheet') ||
    value.includes('workbook') ||
    value.includes('planner') ||
    value.includes('tracker')
  ) {
    return { kind: 'Worksheet', icon: 'table_chart' }
  }
  return { kind: 'Guide', icon: 'description' }
}

export default function CoursesPage() {
  const { user } = useAuth()
  const [tab, setTab] = useState<HubTab>('courses')
  const [query, setQuery] = useState('')
  const [courses, setCourses] = useState<Course[]>([])
  const [completed, setCompleted] = useState<string[]>([])

  useEffect(() => {
    getPublishedCourses().then(setCourses)
  }, [])
  useEffect(() => {
    if (user) setCompleted(getCompletedLessons(user.id))
  }, [user])

  const resources = useMemo(() => {
    const rows: HubResource[] = []
    for (const course of courses) {
      for (const resource of course.resources ?? []) {
        rows.push({ ...resource, id: `${course.id}:${resource.label}`, course })
      }
      for (const lesson of course.lessons ?? []) {
        if (!lesson.resourceLabel) continue
        rows.push({
          id: `${course.id}:${lesson.id}`,
          label: lesson.resourceLabel,
          url: lesson.resourceUrl ?? '',
          course,
        })
      }
    }
    return rows
  }, [courses])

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
      resources.filter(
        (resource) =>
          !q ||
          resource.label.toLowerCase().includes(q) ||
          resource.course.title.toLowerCase().includes(q),
      ),
    [resources, q],
  )

  const inProgress = courses.find((course) => {
    const progress = progressFor(course, completed)
    return progress.started && progress.done < progress.total
  })
  const heroProgress = inProgress ? progressFor(inProgress, completed) : null
  const nextLesson = inProgress?.lessons?.find((lesson) => !completed.includes(lesson.id))

  return (
    <div className="mx-auto flex w-full max-w-[1120px] flex-col gap-8 pb-10">
      <header className="flex flex-col gap-5 pt-2">
        <div>
          <h1 className="text-[24px] font-semibold tracking-[-0.02em] text-on-surface">Resource Hub</h1>
          <p className="mt-1 max-w-[60ch] text-[13px] leading-6 text-on-surface-variant">
            Courses to work through, and the checklists, templates and guides to use alongside them.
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
            { id: 'resources' as const, label: 'Resources', count: resources.length },
          ]).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`-mb-px flex items-center gap-2 border-b-2 pb-2.5 text-[13px] font-medium transition-colors ${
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
                <p className="flex items-center gap-2 text-[11px] font-medium text-primary-container">
                  <span className="h-1.5 w-1.5 rounded-full bg-primary-container" aria-hidden="true" />
                  Continue where you left off
                </p>
                <h2 className="mt-2 text-[18px] font-semibold leading-6 tracking-[-0.01em] text-on-surface">
                  {inProgress.title}
                </h2>
                <p className="mt-1 text-[12px] leading-5 text-on-surface-variant">
                  {heroProgress.done} of {heroProgress.total} lessons complete
                  {nextLesson ? ` · Next: ${nextLesson.title}` : ''}
                </p>
                <div className="mt-3 max-w-sm">
                  <ProgressBar value={heroProgress.pct} />
                </div>
              </div>
              <Link
                to={`/courses/${inProgress.id}`}
                className="flex h-10 shrink-0 items-center justify-center gap-1.5 rounded-md bg-primary-container px-4 text-[13px] font-medium text-white transition-opacity hover:opacity-95"
              >
                Continue course
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">arrow_forward</span>
              </Link>
            </section>
          )}

          <section className="flex flex-col gap-4">
            <div className="flex items-baseline justify-between gap-4">
              <h2 className="text-[16px] font-semibold tracking-[-0.01em] text-on-surface">Explore courses</h2>
              <span className="text-[11px] text-on-surface-variant tabular-nums">
                {visibleCourses.length} {visibleCourses.length === 1 ? 'course' : 'courses'}
              </span>
            </div>

            {visibleCourses.length === 0 ? (
              <div className="border border-line bg-surface-container-lowest px-5 py-10 text-center">
                <p className="text-[14px] font-medium text-on-surface">No courses match “{query}”</p>
                <p className="mt-1 text-[12px] text-on-surface-variant">
                  Try a different topic, or clear the search.
                </p>
                <button
                  type="button"
                  onClick={() => setQuery('')}
                  className="mt-3 text-[12px] font-medium text-primary-container hover:text-primary"
                >
                  Clear search
                </button>
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {visibleCourses.map((course) => {
                  const progress = progressFor(course, completed)
                  const finished = progress.started && progress.done >= progress.total
                  return (
                    <article
                      key={course.id}
                      className="group flex flex-col border border-line bg-surface-container-lowest p-5 transition-colors hover:border-outline-variant"
                    >
                      <div className="flex items-start justify-between gap-3">
                        <span className="flex h-9 w-9 items-center justify-center rounded-md bg-primary-fixed text-on-primary-fixed-variant">
                          <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                            {course.icon}
                          </span>
                        </span>
                        <span className="text-[11px] text-on-surface-variant">
                          {course.modules} modules · {course.free ? 'Free' : course.price ?? 'Paid'}
                        </span>
                      </div>

                      <h3 className="mt-3 text-[16px] font-semibold leading-6 tracking-[-0.01em] text-on-surface">
                        {course.title}
                      </h3>
                      <p className="mt-1.5 line-clamp-2 text-[12px] leading-5 text-on-surface-variant">
                        {course.description}
                      </p>

                      <div className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-on-surface-variant">
                        {course.topics.slice(0, 3).map((topic, index) => (
                          <span key={topic} className="flex items-center gap-2">
                            {index > 0 && (
                              <span className="h-0.5 w-0.5 rounded-full bg-outline" aria-hidden="true" />
                            )}
                            {topic}
                          </span>
                        ))}
                      </div>

                      {progress.started && (
                        <div className="mt-4 flex flex-col gap-1.5">
                          <div className="flex items-center justify-between text-[11px]">
                            <span className="text-on-surface-variant">Progress</span>
                            <span className="text-on-surface tabular-nums">
                              {progress.done}/{progress.total}
                            </span>
                          </div>
                          <ProgressBar value={progress.pct} />
                        </div>
                      )}

                      <div className="mt-auto flex items-center justify-between gap-3 pt-5">
                        <span className="text-[11px] text-on-surface-variant">
                          {course.stats[0]?.label ?? 'Self-paced'}
                        </span>
                        <Link
                          to={`/courses/${course.id}`}
                          className="flex items-center gap-0.5 text-[12px] font-medium text-primary-container transition-colors hover:text-primary"
                        >
                          {finished ? 'Review course' : progress.started ? 'Continue course' : 'Open course'}
                          <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
                            arrow_forward
                          </span>
                        </Link>
                      </div>
                    </article>
                  )
                })}
              </div>
            )}
          </section>
        </div>
      ) : (
        <section className="flex flex-col gap-4">
          <div className="flex items-baseline justify-between gap-4">
            <h2 className="text-[16px] font-semibold tracking-[-0.01em] text-on-surface">Resource library</h2>
            <span className="text-[11px] text-on-surface-variant tabular-nums">
              {visibleResources.length} {visibleResources.length === 1 ? 'resource' : 'resources'}
            </span>
          </div>
          <p className="max-w-[60ch] text-[12px] leading-5 text-on-surface-variant">
            Downloadable worksheets, checklists and templates, organised by the course they belong to.
          </p>

          {visibleResources.length === 0 ? (
            <div className="border border-line bg-surface-container-lowest px-5 py-10 text-center">
              <p className="text-[14px] font-medium text-on-surface">No resources match “{query}”</p>
              <p className="mt-1 text-[12px] text-on-surface-variant">
                Try a different search term, or browse the courses for now.
              </p>
              <button
                type="button"
                onClick={() => setQuery('')}
                className="mt-3 text-[12px] font-medium text-primary-container hover:text-primary"
              >
                Clear search
              </button>
            </div>
          ) : (
            <div className="border-t border-line">
              {visibleResources.map((resource) => {
                const meta = resourceMeta(resource.label)
                const external = Boolean(resource.url && resource.url !== '#')
                const content = (
                  <>
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-surface-container text-on-surface-variant">
                      <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                        {meta.icon}
                      </span>
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="text-[14px] font-medium text-on-surface transition-colors group-hover:text-primary-container">
                        {resource.label}
                      </p>
                      <p className="mt-0.5 truncate text-[11px] text-on-surface-variant">
                        {meta.kind} · {resource.course.title}
                      </p>
                    </div>
                    <span
                      className="material-symbols-outlined text-[16px] text-on-surface-variant/60"
                      aria-hidden="true"
                    >
                      {external ? 'arrow_outward' : 'arrow_forward'}
                    </span>
                  </>
                )
                return external ? (
                  <a
                    key={resource.id}
                    href={resource.url}
                    target="_blank"
                    rel="noreferrer"
                    className="group flex items-center gap-4 border-b border-line py-4 transition-colors hover:bg-surface-container-low/60"
                  >
                    {content}
                  </a>
                ) : (
                  <Link
                    key={resource.id}
                    to={`/courses/${resource.course.id}`}
                    className="group flex items-center gap-4 border-b border-line py-4 transition-colors hover:bg-surface-container-low/60"
                  >
                    {content}
                  </Link>
                )
              })}
            </div>
          )}
        </section>
      )}
    </div>
  )
}
