/*
 * Eureka mock data
 * Avatars are rendered as gradient + initials so the app is fully self-contained.
 */

export interface LiveSession {
  id: string
  title: string
  host: string
  hostDetail: string
  timeBadge: string
  timeTone: 'error' | 'neutral' | 'secondary'
  attendees: number
  saved?: boolean
  /* V1.0 live-session management fields */
  description?: string
  date?: string
  time?: string
  meetingLink?: string
  relatedOpportunityId?: string
  audience?: 'all' | 'students' | 'mentors'
  published?: boolean
}

export const liveSessions: LiveSession[] = [
  {
    id: 'session-fellowship-qa',
    title: 'Fellowship application Q&A with mentors',
    host: 'Eureka Mentors',
    hostDetail: 'Application support team',
    timeBadge: 'Upcoming • 6:00 PM UTC',
    timeTone: 'neutral',
    attendees: 0,
  },
  {
    id: 'session-essay-clinic',
    title: 'Essay clinic: answering the prompt with evidence',
    host: 'Eureka Mentors',
    hostDetail: 'Writing support team',
    timeBadge: 'Upcoming • 5:00 PM UTC',
    timeTone: 'secondary',
    attendees: 0,
  },
]

export type ServiceCategory = 'writing' | 'audit' | 'mentorship' | 'intl'

export interface Service {
  id: string
  category: ServiceCategory
  badge?: string
  badgeIcon?: string
  badgeTone: 'popular' | 'comprehensive' | 'live' | 'neutral'
  title: string
  price: string
  priceUnit: string
  description: string
  features?: { icon: string; label: string }[]
  cta: string
  ctaTone: 'primary' | 'secondary' | 'sage'
  /* V1.0 service administration fields */
  mentorId?: string
  mentorName?: string
  published?: boolean
}

export const serviceCategories: { id: ServiceCategory | 'all'; label: string }[] = [
  { id: 'all', label: 'All Services' },
  { id: 'writing', label: 'Essay & Writing' },
  { id: 'audit', label: 'App Review' },
  { id: 'mentorship', label: '1-on-1 Mentorship' },
  { id: 'intl', label: "Financial & Int'l" },
]

export const services: Service[] = [
  {
    id: 'svc-essay',
    category: 'writing',
    badge: 'Most Popular',
    badgeIcon: 'star',
    badgeTone: 'popular',
    title: 'Application Essay & Statement Feedback',
    price: '$15',
    priceUnit: '/ draft',
    description:
      'Written feedback on one personal statement or motivation essay: structure, clarity, evidence and how well it answers the prompt.',
    features: [
      { icon: 'edit_note', label: 'Inline written comments' },
      { icon: 'psychology', label: 'Prompt fit check' },
      { icon: 'replay', label: 'One follow-up review' },
    ],
    cta: 'Request feedback',
    ctaTone: 'primary',
  },
  {
    id: 'svc-audit',
    category: 'audit',
    badge: 'Comprehensive',
    badgeIcon: 'fact_check',
    badgeTone: 'comprehensive',
    title: 'Eligibility & Application Pack Check',
    price: '$25',
    priceUnit: 'per application',
    description:
      'A mentor checks your eligibility against the official call, reviews your documents checklist and flags missing pieces before you submit.',
    features: [
      { icon: 'fact_check', label: 'Eligibility line-by-line' },
      { icon: 'description', label: 'Document checklist review' },
      { icon: 'flag', label: 'Deadline plan' },
    ],
    cta: 'Request pack check',
    ctaTone: 'primary',
  },
  {
    id: 'svc-mentor',
    category: 'mentorship',
    badge: 'Live Video',
    badgeIcon: 'videocam',
    badgeTone: 'live',
    title: '1-on-1 Application Mentoring Call',
    price: '$20',
    priceUnit: '/ 45 min',
    description:
      'A focused 45-minute call on one opportunity: choosing between options, planning your essay, or preparing for an interview.',
    features: [
      { icon: 'record_voice_over', label: 'Mock interview practice' },
      { icon: 'list_alt', label: 'Application plan review' },
      { icon: 'lightbulb', label: 'Essay brainstorm' },
    ],
    cta: 'Request a call',
    ctaTone: 'primary',
  },
  {
    id: 'svc-intl',
    category: 'intl',
    badgeTone: 'neutral',
    title: 'Funding, Travel & Visa Preparation',
    price: '$10',
    priceUnit: 'or Free w/ aid',
    description:
      'Guidance on acceptance letters, funding proof, visa applications, travel bookings and what to confirm before you leave.',
    features: [
      { icon: 'payments', label: 'Funding proof checklist' },
      { icon: 'description', label: 'Visa document review' },
      { icon: 'flight_takeoff', label: 'Travel preparation plan' },
    ],
    cta: 'Request travel guidance',
    ctaTone: 'sage',
  },
]

export interface SprintMilestone {
  id: string
  title: string
  date: string
  description?: string
  kind?: 'check' | 'deliverable' | 'submission' | 'outcome' | string
}

export interface SprintMasterClass {
  id: string
  title: string
  date: string
  speaker?: string
  imageUrl?: string
  joinLink: string
}

export interface Sprint {
  id: string
  badge: string
  badgeTone: 'secondary' | 'tertiary' | 'neutral'
  title: string
  meta: string
  description: string
  icon: string
  spots: string
  spotsTone: 'secondary' | 'tertiary'
  cta: string
  /* V1.0 sprint management fields */
  objectives?: string[]
  capacity?: number
  startDate?: string
  endDate?: string
  durationDays?: number
  mentorIds?: string[]
  mentorNames?: string[]
  milestones?: SprintMilestone[]
  liveSessionIds?: string[]
  opportunityIds?: string[]
  /** Sprint card / workspace banner image (uploaded data URL or https URL). */
  imageUrl?: string
  /** Live master classes that belong only to this sprint. */
  masterClasses?: SprintMasterClass[]
  published?: boolean
}

export const upcomingSprints: Sprint[] = [
  {
    id: 'sprint-fellowship',
    badge: 'Free Cohort',
    badgeTone: 'secondary',
    title: 'Fellowship Application Sprint',
    meta: '21 days • Apply, get selected, submit',
    description:
      'Work through eligibility, essay drafts and submission with a mentor and a small cohort. The sprint stays open until you share your outcome.',
    icon: 'school',
    spots: 'Open enrollment',
    spotsTone: 'secondary',
    cta: 'Apply to sprint',
  },
]

export type CourseCategory =
  | 'foundations'
  | 'essay'
  | 'research'
  | 'financial'
  | 'progress'

export interface CourseLesson {
  id: string
  moduleTitle: string
  title: string
  content: string
  duration?: string
  resourceLabel?: string
  resourceUrl?: string
}

export interface CourseResource {
  label: string
  url: string
}

export interface Course {
  id: string
  category: CourseCategory
  modules: number
  price?: string
  free?: boolean
  title: string
  description: string
  topics: string[]
  stats: { icon: string; label: string }[]
  cta: string
  ctaIcon: string
  gradient: string
  icon: string
  /* V1.0 course management fields */
  published?: boolean
  lessons?: CourseLesson[]
  resources?: CourseResource[]
}

export const courseTabs: { id: CourseCategory | 'all'; label: string }[] = [
  { id: 'all', label: 'All Pathways' },
  { id: 'progress', label: 'In Progress' },
  { id: 'foundations', label: 'Foundations' },
  { id: 'essay', label: 'Essay Lab' },
  { id: 'research', label: 'Research' },
  { id: 'financial', label: 'Admissions Systems' },
]

export const courses: Course[] = [
  {
    id: 'course-find',
    category: 'foundations',
    modules: 1,
    free: true,
    title: 'Finding & Reading Opportunity Calls',
    description:
      'Learn how to find open fellowships, workshops and exchanges, read the eligibility rules quickly, and avoid scams and pay-to-attend traps.',
    topics: ['Eligibility rules', 'Hidden costs', 'Spotting scams', 'Deadline planning'],
    stats: [
      { icon: 'menu_book', label: '3 lessons' },
      { icon: 'task_alt', label: 'Checklist' },
    ],
    cta: 'Open course',
    ctaIcon: 'arrow_forward',
    gradient: 'from-primary-container to-inverse-primary',
    icon: 'auto_stories',
    lessons: [
      {
        id: 'course-find-l1',
        moduleTitle: 'Module 1: Reading the call',
        title: 'Who is this opportunity for?',
        content:
          'Every call lists eligibility in different words. Look for three things first: who can apply (nationality, residence, age, study level, gender), what is funded (fees, flights, accommodation, meals, stipend), and when applications close. Write each requirement down and mark it yes, no, or not sure. If anything is not sure, check the official FAQ or ask the provider before spending time on the essay.',
        duration: '5 min',
      },
      {
        id: 'course-find-l2',
        moduleTitle: 'Module 1: Reading the call',
        title: 'Hidden costs and warning signs',
        content:
          'A "fully funded" label is not always complete. Check whether travel, visas, insurance and local transport are covered or reimbursed later. Be cautious when a programme asks for an application or registration fee, promises guaranteed selection to paying applicants, or has no verifiable website, social history or past participants. Legitimate competitive programmes publish clear selection steps and contact details.',
        duration: '6 min',
      },
      {
        id: 'course-find-l3',
        moduleTitle: 'Module 1: Reading the call',
        title: 'Build a 3-week application plan',
        content:
          'Work backwards from the deadline. Week 1: confirm eligibility and request documents or referees. Week 2: write and revise your statement. Week 3: collect your documents, complete the form, and submit at least 48 hours early. Put every deadline and next action in one calendar or tracker so nothing depends on memory.',
        duration: '5 min',
      },
    ],
    resources: [],
  },
  {
    id: 'course-essay',
    category: 'essay',
    modules: 1,
    free: true,
    title: 'Writing Essays & Statements That Win',
    description:
      'A practical structure for motivation statements, leadership essays and personal statements, with revision prompts you can use for any application.',
    topics: ['Opening', 'Evidence & impact', 'Prompt fit', 'Revision'],
    stats: [
      { icon: 'edit_note', label: '3 lessons' },
      { icon: 'task_alt', label: 'Revision checklist' },
    ],
    cta: 'Open course',
    ctaIcon: 'arrow_forward',
    gradient: 'from-inverse-primary to-primary-fixed',
    icon: 'edit_note',
    lessons: [
      {
        id: 'course-essay-l1',
        moduleTitle: 'Module 1: Structure & voice',
        title: 'Answer the exact question',
        content:
          'Before writing, underline the verbs in the prompt: describe, explain, demonstrate, propose. A strong essay answers every part with specific evidence. Start with one concrete moment or problem you know well, not a broad statement about your dreams. Keep the opening under 80 words and make the reader want the next sentence.',
        duration: '6 min',
      },
      {
        id: 'course-essay-l2',
        moduleTitle: 'Module 1: Structure & voice',
        title: 'Show impact with detail',
        content:
          'Claims need evidence. Instead of "I am passionate about community health", describe what you saw, what you did, how many people were involved, and what changed. Use one or two stories in depth rather than listing five activities. If you mention a setback, show the decision you made and what you learned from it.',
        duration: '6 min',
      },
      {
        id: 'course-essay-l3',
        moduleTitle: 'Module 1: Structure & voice',
        title: 'Revise until every sentence earns its place',
        content:
          'Finish a full draft, leave it for a few hours, then read it aloud. Cut repetition, remove quotations that do not add meaning, and check that the last paragraph connects back to the opportunity you are applying for. Ask a mentor or peer to tell you what they remember about you after one read — that is your real message.',
        duration: '5 min',
      },
    ],
    resources: [],
  },
  {
    id: 'course-docs',
    category: 'research',
    modules: 1,
    free: true,
    title: 'Documents, Referees & Submission',
    description:
      'Prepare transcripts, recommendation letters, CVs and forms without last-minute panic — including what to send referees.',
    topics: ['Referees', 'Transcripts & CV', 'Forms', 'Submission check'],
    stats: [
      { icon: 'checklist', label: '3 lessons' },
      { icon: 'task_alt', label: 'Document checklist' },
    ],
    cta: 'Open course',
    ctaIcon: 'arrow_forward',
    gradient: 'from-primary-fixed-dim to-primary-container',
    icon: 'folder_open',
    lessons: [
      {
        id: 'course-docs-l1',
        moduleTitle: 'Module 1: Your application pack',
        title: 'Ask for a reference that can speak to specifics',
        content:
          'Choose referees who know your work beyond your grades. Give them your CV, the opportunity description, your draft statement and a short note about what you want them to highlight. Ask at least three weeks before the deadline and send a polite reminder one week before.',
        duration: '5 min',
      },
      {
        id: 'course-docs-l2',
        moduleTitle: 'Module 1: Your application pack',
        title: 'Get your documents ready early',
        content:
          'Request an official or stamped transcript if required, and check whether it must be translated or sent directly by your institution. Keep a PDF copy of every document in one folder named by deadline. For a CV, keep it to one page: education, experience, projects, skills, and two lines explaining your role in each activity.',
        duration: '5 min',
      },
      {
        id: 'course-docs-l3',
        moduleTitle: 'Module 1: Your application pack',
        title: 'Final 48-hour submission check',
        content:
          'Check the form in a desktop browser if possible, confirm file types and size limits, and make sure your name matches your ID exactly. Save a screenshot of the confirmation page and email it to yourself. Submit early — portals get slow in the final hours and time zones can surprise you.',
        duration: '4 min',
      },
    ],
    resources: [],
  },
  {
    id: 'course-funding',
    category: 'financial',
    modules: 1,
    free: true,
    title: 'Funding, Travel & Visa Basics',
    description:
      'Understand what accepted applicants need to confirm, organise and budget for before travelling to an opportunity.',
    topics: ['Acceptance letters', 'Visa documents', 'Budgeting', 'Travel prep'],
    stats: [
      { icon: 'account_balance', label: '3 lessons' },
      { icon: 'task_alt', label: 'Travel checklist' },
    ],
    cta: 'Open course',
    ctaIcon: 'arrow_forward',
    gradient: 'from-primary-container to-primary-fixed',
    icon: 'flight_takeoff',
    lessons: [
      {
        id: 'course-funding-l1',
        moduleTitle: 'Module 1: After you are selected',
        title: 'Read your acceptance and funding letter',
        content:
          'Check what the offer covers in writing: tuition or programme fees, accommodation, meals, flights, visa fees, insurance and local transport. If something is unclear, email the organiser and ask for confirmation in writing before paying for anything yourself.',
        duration: '5 min',
      },
      {
        id: 'course-funding-l2',
        moduleTitle: 'Module 1: After you are selected',
        title: 'Visa and travel documents',
        content:
          'Start visa preparation as soon as you accept. You will usually need an acceptance letter, proof of funding, accommodation details, a valid passport, photos and sometimes biometrics. Confirm processing times and book appointments early. Keep digital and paper copies of every document.',
        duration: '6 min',
      },
      {
        id: 'course-funding-l3',
        moduleTitle: 'Module 1: After you are selected',
        title: 'Arrive prepared',
        content:
          'Share your travel itinerary with your host contact, save offline copies of addresses and emergency numbers, and check what weather and clothing you will need. Know how you will pay for small daily costs before your first stipend arrives. Ask your mentor or host to confirm airport pickup arrangements.',
        duration: '5 min',
      },
    ],
    resources: [],
  },
]

export interface PollOption {
  label: string
  pct: number
  tone: 'secondary' | 'primary'
}

export interface Post {
  id: string
  pinned?: boolean
  guide?: boolean
  author: string
  authorInitials: string
  avatarTone: 'pine' | 'sage' | 'amber' | 'slate'
  badge?: string
  time: string
  tag: string
  title: string
  excerpt: string
  votes: number
  replies: number
  verifiedAnswers?: string
  topAnswer?: string
  poll?: PollOption[]
  pollVotes?: number
  mediaLabel?: string
  mine?: boolean
  /* V1.0 community fields */
  authorId?: string
  authorRole?: 'student' | 'mentor' | 'admin'
  tags?: string[]
  body?: string
  createdAt?: string
}

export interface PostReply {
  id: string
  postId: string
  authorId: string
  authorName: string
  authorRole: 'student' | 'mentor' | 'admin'
  body: string
  createdAt: string
  votes: number
}

export const communityTags = [
  '#Fellowships',
  '#Funding',
  '#Applications',
  '#Essays',
  '#InterviewPrep',
]

export const initialPosts: Post[] = []

export interface OpportunityKeyDate {
  label: string
  date: string
  /** ISO YYYY-MM-DD when the source gives a machine-readable date. */
  isoDate?: string
  /** True when the source only gives an approximate month/period for this date. */
  approximate?: boolean
}

/** Legacy/read-through detail payload stored in evidence.detail before the new columns exist. */
export type OpportunityImageSource =
  | 'og_image'
  | 'json_ld'
  | 'content_img'
  | 'logo_card'
  | 'stock'
  | 'monogram'
  | 'official'
  | 'listing'
  | 'admin_upload'
  | string

export type OpportunityImageStatus = 'ready' | 'fallback' | 'failed' | 'missing' | 'removed' | string

export interface OpportunityDetailBridge {
  about?: string
  benefits?: string[]
  activities?: string[]
  keyDates?: OpportunityKeyDate[]
  notes?: string[]
  contactEmail?: string
  imageUrl?: string
  imageAlt?: string
  imageSource?: string
  imageAttribution?: string
  imageStatus?: string
  imageCheckedAt?: string
  imageHash?: string
  imageWidth?: number | null
  imageHeight?: number | null
  imageBytes?: number | null
  imageFormat?: string
  imageVariants?: Record<string, string>
  imageOriginalUrl?: string
  organizerLogoUrl?: string
  logoSource?: string
}

export interface OpportunityReview {
  status?: 'live' | 'draft' | 'expired' | 'archived' | string
  hard_flags?: string[]
  soft_flags?: string[]
  policy_flags?: string[]
  warnings?: string[]
  draft_reasons?: string[]
  explanations?: Record<string, string>
  explanation?: string
  flagged_canceled?: boolean
  cancellation?: {
    detected?: boolean
    keyword?: string
    snippet?: string
    source_url?: string
    hits?: { keyword?: string; snippet?: string; source_url?: string; source?: string }[]
    flagged_canceled?: boolean
  }
  checked_at?: string
  manual_override?: boolean
}

export interface Opportunity {
  id: string
  title: string
  match: number
  tags: string[]
  award: string
  awardIcon: string
  summary: string
  deadline: string
  /** ISO YYYY-MM-DD when known; null/undefined for rolling deadlines. */
  deadlineDate?: string
  daysLeft: number
  fullRide?: boolean
  flyIn?: boolean
  noEssay?: boolean
  /* V1.0 opportunity administration fields */
  category?: string
  organizer?: string
  requiredDocuments?: string[]
  instructions?: string
  applicationLink?: string
  published?: boolean
  /* Pipeline v2 provenance / verification fields */
  deadlineStatus?: 'fixed' | 'rolling' | 'upcoming' | 'closed' | 'unknown' | string
  verifiedAt?: string
  lastCheckedAt?: string
  sourceName?: string
  sourceUrl?: string
  /** Admin-selected featured status. */
  featured?: boolean
  /** ISO timestamp of when the record was added (maps from DB created_at). */
  createdAt?: string
  /** Two-tier vetting / review metadata (evidence.review). */
  review?: OpportunityReview
  /** Scraper evidence quotes (maps from DB evidence jsonb). */
  evidence?: Record<string, { quote?: string; verified?: boolean } | string | undefined> & {
    detail?: OpportunityDetailBridge
    review?: OpportunityReview
  }
  eligibility?: {
    countries?: string[]
    nationalities?: string[]
    educationLevels?: string[]
    gender?: string
    ageMin?: number | null
    ageMax?: number | null
    majors?: string[]
    interests?: string[]
    notes?: string[]
    /** Institutions or institution types that are excluded / restricted. */
    institutionalRestrictions?: string[]
    /** Whether international applicants are accepted; null/undefined when unstated. */
    internationalAccepted?: boolean | null
    /** Free-text experience requirement (e.g. "Prior research experience preferred"). */
    experienceRequired?: string
    /** Short human-readable eligibility summary extracted from the official call. */
    eligibilitySummary?: string
    /** Screening decision: suitable / restricted_acceptable / excluded / unclear. */
    accessibility?: string
  }
  /* Opportunity detail redesign fields (extracted by the scraper / backfill). */
  about?: string
  benefits?: string[]
  activities?: string[]
  keyDates?: OpportunityKeyDate[]
  notes?: string[]
  contactEmail?: string
  imageUrl?: string
  imageAlt?: string
  imageSource?: OpportunityImageSource
  imageAttribution?: string
  imageStatus?: OpportunityImageStatus
  imageCheckedAt?: string
  imageHash?: string
  imageWidth?: number | null
  imageHeight?: number | null
  imageBytes?: number | null
  imageFormat?: string
  /** Responsive WebP/URL variants keyed by width ("480", "800", "1200"). */
  imageVariants?: Record<string, string>
  imageOriginalUrl?: string
  organizerLogoUrl?: string
  logoSource?: string
}

export const opportunities: Opportunity[] = [
  {
    id: 'opp-mwf',
    title: 'Fully Funded Mandela Washington Fellowship for Young African Leaders',
    match: 96,
    tags: ['Fellowship', 'Leadership', 'Fully Funded'],
    award: 'Fully funded 6-week leadership programme in the United States',
    awardIcon: 'workspace_premium',
    summary:
      'A short leadership programme for young African leaders aged 18–35 with a track record in business, civic engagement or public management.',
    deadline: 'Feb 15, 2027',
    deadlineDate: '2027-02-15',
    daysLeft: 61,
    fullRide: true,
    featured: true,
    createdAt: '2026-11-18T09:15:00.000Z',
    category: 'Fellowship',
    eligibility: {
      countries: ['Africa'],
      nationalities: ['Africa'],
      educationLevels: ['All Levels'],
      ageMin: 18,
      ageMax: 35,
    },
  },
  {
    id: 'opp-youthsummit',
    title: 'Fully Funded African Youth Climate & Innovation Forum',
    match: 92,
    tags: ['Youth Forum', 'Climate', 'Travel Grant'],
    award: 'Travel grant + accommodation + meals',
    awardIcon: 'eco',
    summary:
      'A four-day forum bringing together young African innovators working on climate solutions. Open to students and early-career applicants.',
    deadline: 'Jan 20, 2027',
    deadlineDate: '2027-01-20',
    daysLeft: 35,
    fullRide: true,
    createdAt: '2026-11-24T14:40:00.000Z',
    category: 'Conference',
    eligibility: {
      countries: ['Africa'],
      educationLevels: ['High School', 'Undergraduate', 'Masters', 'Early Career'],
      ageMax: 30,
      interests: ['Climate & Environment'],
    },
  },
  {
    id: 'opp-womenstem',
    title: 'African Women in STEM Research Fellowship',
    match: 90,
    tags: ['STEM', 'Women', 'Mentorship'],
    award: 'Stipend + research mentorship + travel support',
    awardIcon: 'science',
    summary:
      'A funded research mentorship programme for African women studying or working in science, technology, engineering and mathematics.',
    deadline: 'Mar 1, 2027',
    deadlineDate: '2027-03-01',
    daysLeft: 75,
    fullRide: false,
    featured: true,
    createdAt: '2026-11-27T08:05:00.000Z',
    category: 'Fellowship',
    eligibility: {
      countries: ['Africa'],
      educationLevels: ['Undergraduate', 'Masters', 'PhD'],
      gender: 'female',
      majors: ['Computer Science', 'Engineering', 'Mathematics / Physics', 'Medicine / Health'],
      interests: ['STEM Research'],
    },
  },
  {
    id: 'opp-essaycomp',
    title: '2,000 USD Pan-African Youth Essay Competition',
    match: 84,
    tags: ['Essay', 'Cash Prize', 'No Fee'],
    award: '$2,000 prize + publication',
    awardIcon: 'edit_note',
    summary:
      'An essay competition for African students aged 16–24 on the future of education in Africa. No application fee.',
    deadline: 'Feb 1, 2027',
    deadlineDate: '2027-02-01',
    daysLeft: 47,
    fullRide: false,
    createdAt: '2026-12-02T11:20:00.000Z',
    category: 'Competition',
    eligibility: {
      countries: ['Africa'],
      educationLevels: ['High School', 'Undergraduate'],
      ageMin: 16,
      ageMax: 24,
      interests: ['Writing & Journalism', 'Education'],
    },
  },
  {
    id: 'opp-exchange',
    title: 'Fully Funded Global Youth Exchange & Civic Leadership Programme',
    match: 88,
    tags: ['Exchange', 'Fully Funded', 'Civic Leadership'],
    award: 'Tuition + flights + homestay + meals',
    awardIcon: 'flight_takeoff',
    summary:
      'A short international exchange for young people active in their communities. Open to applicants from any country; priority for under-represented regions.',
    deadline: 'Jan 30, 2027',
    deadlineDate: '2027-01-30',
    daysLeft: 45,
    fullRide: true,
    createdAt: '2026-12-08T16:30:00.000Z',
    category: 'Fellowship',
    eligibility: {
      countries: ['Global'],
      nationalities: ['Global'],
      educationLevels: ['High School', 'Undergraduate', 'Early Career'],
      ageMin: 18,
      ageMax: 26,
      interests: ['Leadership', 'Community Development'],
    },
  },
  {
    id: 'opp-research',
    title: 'Short-Term Research Placement for African Undergraduates',
    match: 82,
    tags: ['Research', 'Summer', 'Stipend'],
    award: 'Monthly stipend + lab placement',
    awardIcon: 'biotech',
    summary:
      'An eight-week research placement for African university students in labs across the continent. Check the official page for eligible countries.',
    deadline: 'Rolling',
    daysLeft: 0,
    fullRide: false,
    createdAt: '2026-12-14T10:10:00.000Z',
    category: 'Internship',
    eligibility: {
      countries: ['Africa'],
      educationLevels: ['Undergraduate'],
      majors: ['Biology / Pre-Med', 'Medicine / Health', 'Chemistry', 'Environmental Science'],
      interests: ['STEM Research'],
    },
  },
]
