export interface Category {
  id: string
  label: string
}

export const CATEGORIES: Category[] = [
  { id: 'general', label: 'General' },
  { id: 'technology', label: 'Technology' },
  { id: 'psychology', label: 'Psychology' },
  { id: 'entrepreneurship', label: 'Entrepreneurship' },
  { id: 'society', label: 'Society' },
  { id: 'personal-finance', label: 'Personal Finance' },
  { id: 'history', label: 'History' },
  { id: 'creativity', label: 'Creativity' },
]

export const QUESTIONS: Record<string, string[]> = {
  general: [
    'What is a belief you held strongly five years ago that you no longer agree with?',
    'Describe a moment when you surprised yourself.',
    'What does a good life actually look like to you?',
    'If you could give your younger self one piece of advice, what would it be?',
    'What is something small that consistently brings you joy?',
    'When did you last change your mind about something important?',
    'What would you attempt if you knew you could not fail?',
    'Describe the person you are becoming.',
  ],
  technology: [
    'Will artificial intelligence make us more creative or less creative?',
    'What technology do you use every day that you could not live without?',
    'Should social media platforms be regulated like utilities?',
    'What is the most important skill a person can learn in the age of AI?',
    'Do you think technology brings people closer together or pushes them apart?',
    'What invention from the last decade will history remember most?',
  ],
  psychology: [
    'Why do people defend beliefs that evidence has disproven?',
    'Is happiness a choice, a habit, or an accident?',
    'What is the difference between confidence and arrogance?',
    'How much of who we are is shaped by our childhood?',
    'Why do we remember painful memories more vividly than happy ones?',
    'Can someone truly know themselves, or are we always guessing?',
  ],
  entrepreneurship: [
    'What is the most underrated quality of a successful founder?',
    'Should every employee think like an entrepreneur?',
    'What is the biggest myth about starting a business?',
    'When is the right time to quit your job and start something?',
    'Does money change people, or does it only reveal them?',
    'What would you build if you had unlimited resources?',
  ],
  society: [
    'What is one institution that needs to be reformed, and how?',
    'Are we raising a generation that is too sensitive or not sensitive enough?',
    'What does community mean in a world of remote everything?',
    'Should voting be mandatory?',
    'What responsibility do the wealthy have toward society?',
    'Is progress always good, or does it come at a cost?',
  ],
  'personal-finance': [
    'What is the relationship between money and happiness?',
    'Should everyone learn to invest before they learn to drive?',
    'Is it better to save aggressively or enjoy your money now?',
    'What is one financial habit you wish you had learned earlier?',
    'Does debt ever make sense?',
    'What would financial freedom actually change in your life?',
  ],
  history: [
    'Which historical figure do you most want to have a conversation with?',
    'What lesson from history do you think we are repeating right now?',
    'Would you rather live in the past or the future?',
    'What is the most misunderstood event in history?',
    'How much does the past really determine our present?',
    'What would you preserve from history if you could choose one thing?',
  ],
  creativity: [
    'Where do your best ideas actually come from?',
    'Is creativity a talent or a practice?',
    'What is the role of boredom in creative work?',
    'Should art aim to please or to challenge?',
    'What is something creative you made that you are proud of?',
    'Can constraints make creativity better?',
  ],
}

export const RESEARCH_QUESTIONS: Record<string, string[]> = {
  general: [
    'Compare two competing frameworks for measuring national well-being beyond GDP. Which captures human flourishing better, and why?',
    'Investigate how one major city successfully reduced traffic congestion or housing costs over the past two decades. What trade-offs did it accept?',
    'Examine the evidence behind the 10,000-hour rule versus deliberate practice research. Where does the popular narrative break down?',
    'Compare remote-first and in-person organizational models using empirical productivity and retention studies. Under what conditions does each win?',
    'Investigate a widely cited statistical claim in public debate and trace it back to its original study. How well does the evidence hold up?',
    'Compare how two countries approach universal healthcare or higher education funding. What outcomes and compromises emerge?',
  ],
  technology: [
    'Compare open-weights and proprietary frontier AI models on safety, cost, and ecosystem innovation. Which trajectory creates stronger long-term benefits?',
    'Investigate the energy and water footprint of large-scale data centers compared with other industrial sectors. What mitigation strategies show real promise?',
    'Examine how right-to-repair legislation in the EU and US has affected device longevity and manufacturer economics. What does the evidence show?',
    'Compare end-to-end encryption policies across democratic governments. How have regulators attempted to balance privacy and law enforcement?',
    'Investigate a major past technology hype cycle—such as 3D printing, VR, or blockchain—and identify why adoption diverged from early forecasts.',
    'Evaluate the empirical evidence on smartphone bans in schools across different regions. What measurable effects appear in learning and well-being?',
  ],
  psychology: [
    'Compare cognitive behavioral therapy (CBT) and acceptance and commitment therapy (ACT) in clinical meta-analyses. For which conditions do their mechanisms differ most?',
    'Investigate the replication crisis in social psychology. Which famous findings failed to replicate, and how have research standards changed since?',
    'Examine the neurobiological and behavioral evidence on sleep deprivation versus alcohol impairment. Why do people systematically underestimate cognitive fatigue?',
    'Compare intrinsic and extrinsic motivation studies in workplace and educational settings. When do financial incentives backfire?',
    'Investigate how bilingualism affects executive function and cognitive reserve across the lifespan. What do recent meta-analyses conclude?',
    'Examine longitudinal studies on social media use and adolescent mental health. How do researchers distinguish correlation from causation?',
  ],
  entrepreneurship: [
    'Compare the unit economics and growth paths of bootstrapped B2B SaaS companies versus venture-backed competitors in the same market.',
    'Investigate why a once-dominant startup failed despite raising substantial capital. Was the primary cause market timing, governance, or business model?',
    'Examine the empirical evidence on founder age and startup success. How do data-driven findings compare with Silicon Valley stereotypes?',
    'Compare marketplace, subscription, and usage-based pricing models across modern software businesses. When does switching models unlock growth?',
    'Investigate how regulatory moats shape competition in fintech or healthcare startups. Do regulations protect incumbents or create durable niches?',
    'Compare two contrasting acquisition or IPO case studies from the last decade. What factors determined whether the outcome created lasting value?',
  ],
  society: [
    'Compare the outcomes of universal basic income (UBI) pilot programs in at least two countries. What changed in employment, health, and spending?',
    'Investigate demographic aging in Japan, South Korea, or Europe. Which policy responses have meaningfully slowed workforce contraction?',
    'Examine how algorithmic news feeds versus public-interest journalism models affect civic trust and polarization across different countries.',
    'Compare zoning reform efforts in two major metropolitan areas. What evidence exists on their impact on housing supply and affordability?',
    'Investigate how declining third places correlate with loneliness trends. Which community-rebuilding interventions show evidence of working?',
    'Compare carbon pricing mechanisms—carbon taxes versus cap-and-trade—in practice. Which jurisdictions achieved measurable emissions reductions without severe backlash?',
  ],
  'personal-finance': [
    'Compare passive index investing and active management over 15-to-20-year horizons using SPIVA or academic data. Where, if anywhere, does active management persist?',
    'Investigate the historical performance of the 4% retirement withdrawal rule across international markets and high-inflation periods. What adjustments do researchers recommend?',
    'Compare renting plus investing the difference against homeownership across different interest-rate and price-to-rent regimes.',
    'Examine behavioral finance research on why retail investors underperform the funds they invest in. Which automated mechanisms reduce timing mistakes?',
    'Compare tax-advantaged retirement systems across two countries. How do default rules and contribution limits shape long-term participation?',
    'Investigate the evidence on financial literacy mandates in high schools. Which curriculum approaches measurably improve adult financial behavior?',
  ],
  history: [
    'Compare how two major empires or states managed currency debasement and fiscal crisis. What structural patterns preceded recovery or collapse?',
    'Investigate the economic and social consequences of the printing press versus the telegraph. How did each transform political authority?',
    'Examine primary-source debates around the Marshall Plan’s actual contribution to postwar European recovery compared with domestic reforms.',
    'Compare the public health responses to the 1918 influenza pandemic across two cities. What explains the stark divergence in mortality rates?',
    'Investigate how the invention of containerization reshaped global trade, port cities, and labor markets in the mid-20th century.',
    'Compare two peaceful transitions from authoritarian rule to democracy in the 20th century. What institutional safeguards proved decisive?',
  ],
  creativity: [
    'Compare the creative processes of two renowned artists, architects, or scientists through their notebooks and biographies. What habits overlap?',
    'Investigate psychological and neuroscience research on mind-wandering and incubation effects in problem-solving. When does stepping away actually help?',
    'Examine how copyright and public-domain laws have historically influenced artistic movements, sampling, and adaptation.',
    'Compare studio or ensemble creative environments (such as Bell Labs, Pixar, or Bauhaus) to identify the structural conditions that sustained breakthroughs.',
    'Investigate empirical studies on constraints in creative tasks. What types of constraints spark originality rather than frustration?',
    'Compare how human creators and generative AI tools perform on divergent-thinking benchmarks. Where do their strengths fundamentally diverge?',
  ],
}

export const MODES = [
  { id: 'off-the-cuff', label: 'Off the cuff' },
  { id: 'deep-research', label: 'Deep research' },
] as const

export type ModeId = (typeof MODES)[number]['id']
