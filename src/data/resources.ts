export type ResourceCategory =
  | 'Resumes & CVs'
  | 'Essays & statements'
  | 'Applications'
  | 'Interviews'
  | 'Research'
  | 'Finance'

export type ResourceFormat = 'PDF' | 'Template' | 'Spreadsheet' | 'Template pack' | 'Guide'

export interface LibraryResource {
  id: string
  title: string
  blurb: string
  category: ResourceCategory
  format: ResourceFormat
  pages: string
  icon: string
  price?: number
  file?: string
  preview: string[]
  includes: string[]
  updated: string
}

export const resourceCategories: ResourceCategory[] = [
  'Resumes & CVs',
  'Essays & statements',
  'Applications',
  'Interviews',
  'Research',
  'Finance',
]

export const libraryResources: LibraryResource[] = [
  {
    id: 'resume-starter',
    title: 'Resume & CV starter template',
    blurb:
      'A clean one-page structure for internships, research roles and first jobs, with guidance on what to include at each stage.',
    category: 'Resumes & CVs',
    format: 'Template',
    pages: '3 pages',
    icon: 'description',
    file: '/resources/resume-starter.md',
    preview: [
      'A good student CV is not a list of everything you have done. It is a short argument for why you are worth interviewing.',
      'Start with contact details, then education, experience, projects and skills. Keep each bullet to one result, one action and one number where possible.',
    ],
    includes: [
      'One-page CV layout with editable sections',
      'Bullet-writing formula and strong verbs',
      'Guidance for applicants with limited work experience',
    ],
    updated: 'December 2026',
  },
  {
    id: 'scholarship-tracker',
    title: 'Scholarship tracker',
    blurb:
      'A simple spreadsheet for tracking deadlines, documents, portals and follow-ups across every programme you apply to.',
    category: 'Finance',
    format: 'Spreadsheet',
    pages: '6 columns',
    icon: 'table_chart',
    file: '/resources/scholarship-tracker.csv',
    preview: [
      'Most students do not miss a deadline because they forgot it. They miss it because the deadline was buried in an email or a portal they had not opened in three weeks.',
      'Use one row per opportunity and keep the next action visible: request a transcript, ask for a recommendation, pay a fee or submit.',
    ],
    includes: [
      'Deadline, status and next-action columns',
      'Document checklist per opportunity',
      'A simple weekly review routine',
    ],
    updated: 'December 2026',
  },
  {
    id: 'cold-email',
    title: 'Cold email to a professor',
    blurb:
      'A short, respectful template for asking about research assistantships, lab visits, supervision or a quick conversation.',
    category: 'Applications',
    format: 'Template',
    pages: '2 pages',
    icon: 'mail',
    file: '/resources/cold-email.md',
    preview: [
      'Subject: Prospective research assistant — interest in [lab topic]',
      'Dear Professor [Name], I am a [year] student at [institution] studying [field]. I read your recent work on [specific paper or project] and was struck by [one specific detail].',
    ],
    includes: [
      'Three short email templates for different asks',
      'A follow-up note that does not feel pushy',
      'How to attach a CV without overwhelming the reader',
    ],
    updated: 'December 2026',
  },
  {
    id: 'interview-bank',
    title: 'Interview question bank',
    blurb:
      'Forty practice questions for scholarship, university and programme interviews, with notes on what interviewers are listening for.',
    category: 'Interviews',
    format: 'Guide',
    pages: '12 pages',
    icon: 'record_voice_over',
    file: '/resources/interview-questions.md',
    preview: [
      'Interviewers are rarely testing whether you have memorised a perfect answer. They are checking whether you can think clearly, listen and explain your choices.',
      'Practise saying one concrete story out loud. Then practise saying it in half the time.',
    ],
    includes: [
      'Questions about motivation, leadership and setbacks',
      'Prompts for scholarship and financial-need conversations',
      'A one-page preparation sheet',
    ],
    updated: 'December 2026',
  },
  {
    id: 'research-abstract',
    title: 'Research abstract outline',
    blurb:
      'A fill-in structure for turning a project, experiment or independent study into a clear abstract and a short portfolio entry.',
    category: 'Research',
    format: 'Template',
    pages: '2 pages',
    icon: 'science',
    file: '/resources/research-abstract.md',
    preview: [
      'An abstract is not a summary of everything you did. It is a compressed version of the question, the method, the result and why it matters.',
      'Use four short paragraphs: context, question, approach, finding. If a sentence does not help the reader understand one of those, cut it.',
    ],
    includes: [
      'Four-paragraph abstract skeleton',
      'A checklist for clarity and length',
      'Space for a lay summary you can reuse in applications',
    ],
    updated: 'December 2026',
  },
  {
    id: 'activities-worksheet',
    title: 'Activities list worksheet',
    blurb:
      'A worksheet for choosing and describing the activities, jobs and responsibilities that belong in an application.',
    category: 'Applications',
    format: 'Guide',
    pages: '4 pages',
    icon: 'checklist',
    file: '/resources/activities-worksheet.md',
    preview: [
      'You do not need ten impressive activities. You need a small set that shows what you actually do, what you care about and what you have changed.',
      'For each item, write the action, the scale and the result. Then trim the description until every word is doing work.',
    ],
    includes: [
      'A shortlisting exercise for 6–10 activities',
      'Description formulas with examples',
      'Prompts for family responsibilities and informal work',
    ],
    updated: 'December 2026',
  },
  {
    id: 'essay-example',
    title: 'Annotated personal statement example',
    blurb:
      'One complete essay with margin notes on the opening, the turn, the ending and the choices a reader can see.',
    category: 'Essays & statements',
    format: 'Guide',
    pages: '5 pages',
    icon: 'edit_note',
    file: '/resources/essay-example.md',
    preview: [
      'The first sentence does not need to be dramatic. It needs to make the reader want the second sentence.',
      'Watch how this essay moves from a small, ordinary scene to a clear statement of what the writer now understands — without announcing the lesson.',
    ],
    includes: [
      'A full example essay',
      'Margin notes on structure and voice',
      'A short revision checklist',
    ],
    updated: 'December 2026',
  },
  {
    id: 'admitted-essays',
    title: '50 admitted personal statements',
    blurb:
      'A curated pack of personal statements from students admitted to competitive programmes, with notes on structure, voice and pacing.',
    category: 'Essays & statements',
    format: 'PDF',
    pages: '96 pages',
    icon: 'menu_book',
    price: 9,
    preview: [
      'These essays are not here to be copied. They are here so you can see how a real student turns a small, specific moment into a larger point about who they are.',
      'Read three essays in one sitting. Then close the file and write one paragraph about a moment you have never used in an application before.',
    ],
    includes: [
      '50 full personal statements across fields and backgrounds',
      'Editor notes on openings, structure and revision',
      'A short guide to finding your own subject',
    ],
    updated: 'December 2026',
  },
  {
    id: 'scholarship-essays',
    title: 'Winning scholarship essays',
    blurb:
      'Twenty scholarship essays with annotated commentary on how they answer the prompt, show need and make a case for funding.',
    category: 'Essays & statements',
    format: 'PDF',
    pages: '58 pages',
    icon: 'workspace_premium',
    price: 7,
    preview: [
      'Scholarship essays are shorter than personal statements, which means every sentence has to earn its place.',
      'The strongest essays answer the prompt directly, show one or two concrete details, and make a clear connection between the student and the funder’s purpose.',
    ],
    includes: [
      '20 annotated scholarship essays',
      'Prompt-by-prompt breakdowns',
      'A short checklist before you submit',
    ],
    updated: 'December 2026',
  },
  {
    id: 'activity-examples',
    title: 'Activities list examples that stand out',
    blurb:
      'A pack of example activity descriptions with word-by-word notes on what makes them clear, credible and specific.',
    category: 'Applications',
    format: 'PDF',
    pages: '24 pages',
    icon: 'list_alt',
    price: 5,
    preview: [
      'A strong activity line usually follows a simple pattern: what you did, for whom, at what scale, and what changed.',
      'Weak: “Helped at community event.” Stronger: “Coordinated registration for 120 attendees and trained 8 volunteers for a community health fair.”',
    ],
    includes: [
      '60 example activity descriptions',
      'Before-and-after rewrites',
      'Guidance for research, work and family roles',
    ],
    updated: 'December 2026',
  },
  {
    id: 'aid-appeal',
    title: 'Financial aid appeal letter pack',
    blurb:
      'Templates and examples for asking a university to review an aid offer when your family’s circumstances have changed.',
    category: 'Finance',
    format: 'Template pack',
    pages: '8 pages',
    icon: 'request_quote',
    price: 6,
    preview: [
      'An appeal is a request for a second look, not a negotiation. It works best when you explain the change clearly and attach documentation.',
      'State the new circumstance, show the financial effect, and ask for a specific review. Keep the letter to one page.',
    ],
    includes: [
      'Three appeal letter templates',
      'A documentation checklist',
      'A follow-up email after a decision',
    ],
    updated: 'December 2026',
  },
  {
    id: 'intl-cv',
    title: 'International student CV guide',
    blurb:
      'How to adapt a CV for universities and employers in different countries, including common length and formatting expectations.',
    category: 'Resumes & CVs',
    format: 'PDF',
    pages: '32 pages',
    icon: 'public',
    price: 4,
    preview: [
      'A CV that works in one country can look unusual in another. Length, photo conventions and the place of grades all vary.',
      'This guide shows the differences and gives you one flexible master CV you can trim for each audience.',
    ],
    includes: [
      'Country-by-country formatting notes',
      'A master CV you can adapt',
      'Guidance for gaps, transfers and unusual paths',
    ],
    updated: 'December 2026',
  },
  {
    id: 'portfolio-kit',
    title: 'Creative portfolio layout kit',
    blurb:
      'A simple structure for presenting design, art, writing or build projects in a portfolio that reads clearly online.',
    category: 'Applications',
    format: 'Template pack',
    pages: '18 pages',
    icon: 'palette',
    price: 8,
    preview: [
      'A portfolio is a sequence, not an archive. The order should tell the reader what you care about before they reach your best piece.',
      'Use a short project page: one clear image, two sentences of context, and a note on your specific contribution.',
    ],
    includes: [
      'Project page templates for five disciplines',
      'A selection and sequencing exercise',
      'A checklist for export and file size',
    ],
    updated: 'December 2026',
  },
]
