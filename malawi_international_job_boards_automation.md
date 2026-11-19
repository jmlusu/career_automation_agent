# Malawi and International Job-Search Source Registry

## Automation Instructions and Job-Board Directory

**Document purpose:** Provide an operational source list and collection
rules for an automated job-search system targeting opportunities in
Malawi and international opportunities for eligible Malawian applicants.

**Scope:** Malawi-based employment, Africa-wide opportunities,
international remote work, consulting contracts, and relocation or
visa-sponsored employment.

**Important:** Inclusion in this directory does not guarantee that a
vacancy is current, legitimate, accessible from Malawi, or open to
Malawian citizens. The automation must verify eligibility and the
original employer posting before treating an opportunity as actionable.

------------------------------------------------------------------------

# 1. Automation objectives

Build a repeatable pipeline that:

1.  Searches the approved source directory on a scheduled basis.
2.  Collects job advertisements and their original source URLs.
3.  Extracts structured vacancy details and full job descriptions where
    accessible.
4.  Deduplicates vacancies appearing on multiple boards.
5.  Checks whether a Malawian citizen residing in Malawi can apply.
6.  Checks employment location, work authorisation, sponsorship and
    relocation requirements.
7.  Compares eligible vacancies against the read-only Master Resume and
    approved supplementary documents.
8.  Produces a job-match report with evidence and an explainable score.
9.  Shortlists roles for human review.
10. Preserves source evidence, dates, decisions and status changes.

The system must not submit applications, send emails, create accounts,
or represent the candidate to an employer without explicit human
approval.

# 2. Search geography and candidate eligibility

Use these search scopes:

  -----------------------------------------------------------------------
  Scope                   Definition              Default treatment
  ----------------------- ----------------------- -----------------------
  Malawi                  Roles physically based  Search and assess
                          in Malawi, including    
                          Lilongwe, Blantyre,     
                          Mzuzu, Zomba and other  
                          districts               

  Africa-wide             Roles open to           Check whether Malawi is
                          applicants in multiple  included
                          African countries       

  Worldwide remote        Remote roles with no    Verify the exact
                          country restriction, or country policy
                          an explicit list that   
                          includes Malawi         

  International           Roles based outside     Check work permit and
  relocation              Malawi that may accept  sponsorship
                          foreign applicants      

  Consultancy / contract  Remote or               Check country, tax,
                          location-based          contracting and payment
                          consulting assignments  restrictions
  -----------------------------------------------------------------------

**Never assume:** - "Remote" means worldwide. - "Africa" includes every
African country. - "Applicants must be authorised to work" means
sponsorship is available. - An employer sponsors visas merely because it
has sponsored other candidates before. - A job-board location filter
proves eligibility. - A vacancy is still open because an aggregator
continues to display it.

Record the exact eligibility wording from the employer or original
vacancy whenever possible.

# 3. Source directory

## 3.1 Malawi-specific job boards and vacancy sources

  --------------------------------------------------------------------------------------------------------------------------------------------
  Source            URL                                                                                    Source type       Automation notes
  ----------------- -------------------------------------------------------------------------------------- ----------------- -----------------
  CareerAd Malawi   https://careeradmw.com/jobs                                                            Local job board   High-priority
                                                                                                                             Malawi discovery
                                                                                                                             source

  Job Centre Malawi https://jobcentre.mw/                                                                  Local job board   High-priority
                                                                                                                             Malawi discovery
                                                                                                                             source

  Aganyu            https://aganyu.com/                                                                    Opportunities     Jobs,
                                                                                                           platform          internships,
                                                                                                                             grants and remote
                                                                                                                             opportunities;
                                                                                                                             classify by type

  Malawi Living Hub https://malawilivinghub.com/jobs                                                       Local vacancy     Check current
                                                                                                           source            page availability
                                                                                                                             and posting dates

  OppsMalawi        https://oppsmalawi.com/skills-careers                                                  Opportunities     May include
                                                                                                           directory         non-employment
                                                                                                                             opportunities;
                                                                                                                             filter carefully

  Malawi24          https://www.malawi24.com/marketplace/jobs                                              Local classifieds Treat listings as
                                                                                                           / vacancy source  leads; verify
                                                                                                                             employer and
                                                                                                                             original posting

  Open              https://openopportunities.org/opportunities-country/malawi/                            Opportunities     Includes
  Opportunities                                                                                            directory         fellowships,
                                                                                                                             internships and
                                                                                                                             grants; do not
                                                                                                                             classify all
                                                                                                                             entries as jobs

  PollsAfrica       https://pollsafrica.com/jobs/malawi                                                    Vacancy           May republish or
                                                                                                           aggregator        link to other
                                                                                                                             sources;
                                                                                                                             deduplicate
                                                                                                                             against originals

  Malawi Government https://www.google.com/search?q=Malawi+Government+recruitment+vacancies                Search discovery  Find official
  vacancies                                                                                                                  ministry and
                                                                                                                             department
                                                                                                                             notices; capture
                                                                                                                             official source

  Malawi Public     https://www.google.com/search?q=Malawi+Public+Service+Commission+vacancies             Search discovery  Prefer official
  Service                                                                                                                    PSC notices and
  Commission                                                                                                                 application
                                                                                                                             portals

  Local Government  https://www.google.com/search?q=Malawi+Local+Government+Service+Commission+vacancies   Search discovery  Prefer official
  Service                                                                                                                    commission
  Commission                                                                                                                 notices
  --------------------------------------------------------------------------------------------------------------------------------------------

**Unverified / discovery-only entries:** "Malawi Jobs Online" and "Macro
1 Jobs" appeared in an earlier working list without a confirmed
canonical vacancy URL. Do not configure them as trusted automated
endpoints until an operator verifies the exact website and ownership.
Discover using: -
https://www.google.com/search?q=Malawi+Jobs+Online+vacancies -
https://www.google.com/search?q=Macro+1+Jobs+Malawi

## 3.2 International development, NGO and humanitarian job sources

  -----------------------------------------------------------------------------------------------------------------
  Source            URL                                                      Source type          Automation notes
  ----------------- -------------------------------------------------------- -------------------- -----------------
  ReliefWeb Jobs    https://reliefweb.int/jobs                               Humanitarian vacancy Strong source for
                                                                             platform             Malawi and
                                                                                                  regional
                                                                                                  development roles

  Development       https://developmentcareers.org/location/jobs-in-malawi   Development-sector   Filter for Malawi
  Careers                                                                    vacancy source       and relevant
                                                                                                  regions

  Devex             https://www.devex.com/jobs                               Development-sector   Some content may
                                                                             jobs                 require an
                                                                                                  account or
                                                                                                  subscription

  Impactpool        https://www.impactpool.org/                              International        Check
                                                                             organisation         nationality, duty
                                                                             recruitment          station and
                                                                                                  contract
                                                                                                  eligibility

  UNjobs            https://unjobs.org/                                      UN and international Follow through to
                                                                             development          the original
                                                                             aggregator           employer

  Idealist          https://www.idealist.org/                                Non-profit           Check country
                                                                             employment           restrictions and
                                                                                                  work
                                                                                                  authorisation

  DevelopmentAid    https://www.developmentaid.org/                          Development jobs and Separate
                                                                             procurement          employment from
                                                                                                  tenders, grants
                                                                                                  and consulting
                                                                                                  notices

  NGO Jobs in       https://ngojobsinafrica.com/                             Africa-focused NGO   Verify original
  Africa                                                                     vacancy source       employer and
                                                                                                  closing date

  Opportunities for https://www.opportunitiesforafricans.com/                Opportunities        Includes
  Africans                                                                   aggregator           fellowships,
                                                                                                  scholarships and
                                                                                                  programmes;
                                                                                                  classify
                                                                                                  correctly

  Opportunity Hub   https://opportunity.africanofilter.org/directory         Opportunities        Directory
                                                                             directory            discovery; verify
                                                                                                  each linked
                                                                                                  opportunity
  -----------------------------------------------------------------------------------------------------------------

## 3.3 Professional, corporate and general job platforms

  ------------------------------------------------------------------------------------------------------
  Source            URL                                              Source type       Automation notes
  ----------------- ------------------------------------------------ ----------------- -----------------
  LinkedIn Jobs     https://www.linkedin.com/jobs/                   Professional job  Search Malawi and
                                                                     platform          remote; respect
                                                                                       platform terms
                                                                                       and access
                                                                                       controls

  BrighterMonday    https://www.brightermonday.com/                  African job       Check Malawi
                                                                     platform          availability and
                                                                                       country coverage

  Indeed            https://www.indeed.com/                          General job       Set location
                                                                     platform          explicitly;
                                                                                       follow employer
                                                                                       link

  Glassdoor         https://www.glassdoor.com/Job/index.htm          Jobs and employer Separate job
                                                                     information       listings from
                                                                                       reviews and
                                                                                       salary content

  Careerjet         https://www.careerjet.com/                       Job aggregator    Deduplicate
                                                                                       against original
                                                                                       employer postings

  Google Jobs       https://www.google.com/search?q=jobs+in+Malawi   Search discovery  Search-result
                                                                                       feature, not a
                                                                                       guaranteed stable
                                                                                       API or standalone
                                                                                       job board

  AfricaWork        https://www.africa-work.com/                     Pan-African       Search country
                                                                     recruitment       and role filters

  JobnetAfrica      https://www.jobnetafrica.com/                    Executive and     Check geography
                                                                     management        and candidate
                                                                     recruitment       eligibility

  Careers in Africa https://www.careersinafrica.com/                 Africa-focused    Check country
                                                                     recruitment       coverage and
                                                                                       application route

  Reconnect Africa  https://www.reconnectafrica.com/                 African           Check vacancy
                                                                     professional      recency and
                                                                     opportunities     employer source

  CA Global         https://www.caglobalint.com/                     Specialist        Relevant for
                                                                     recruitment       professional and
                                                                                       senior roles

  Africarrieres     https://africarrieres.com/                       Africa-wide       Verify country
                                                                     recruitment       coverage for each
                                                                                       role
  ------------------------------------------------------------------------------------------------------

## 3.4 International remote-work platforms

  --------------------------------------------------------------------------------------------------------
  Source            URL                                             Source type         Automation notes
  ----------------- ----------------------------------------------- ------------------- ------------------
  Himalayas         https://himalayas.app/jobs                      Remote job platform Inspect country
                                                                                        eligibility on
                                                                                        each listing

  Working Nomads    https://www.workingnomads.com/jobs              Remote job platform Check location and
                                                                                        time-zone
                                                                                        restrictions

  Jobgether         https://jobgether.com/                          Remote and          Verify original
                                                                    location-filtered   employer posting
                                                                    jobs                

  Jobspresso        https://jobspresso.co/                          Curated remote jobs Check country
                                                                                        restrictions

  Dynamite Jobs     https://dynamitejobs.com/                       Remote jobs         Check whether
                                                                                        worldwide
                                                                                        applicants are
                                                                                        accepted

  Remotely          https://remotely.works/                         Remote job platform Verify listing
                                                                                        availability and
                                                                                        employer

  Remote.co         https://remote.co/remote-jobs/                  Remote job platform Read geographic
                                                                                        eligibility
                                                                                        details

  JustRemote        https://justremote.co/                          Remote job platform Check country and
                                                                                        regional filters

  Remote100K        https://remote100k.com/                         Remote job          Treat salary
                                                                    discovery           claims and
                                                                                        availability as
                                                                                        listing-specific

  We Work Remotely  https://weworkremotely.com/                     Remote job platform Check permitted
                                                                                        hiring countries

  Remote OK         https://remoteok.com/                           Remote job platform Check country
                                                                                        restrictions and
                                                                                        employer details

  Remotive          https://remotive.com/                           Remote job platform Use location and
                                                                                        category filters

  FlexJobs          https://www.flexjobs.com/                       Curated flexible    Subscription may
                                                                    and remote jobs     be required;
                                                                                        verify country
                                                                                        access

  WorkAfro          https://workafro.com/                           Africa-focused      Confirm whether
                                                                    remote work         Malawi is included
                                                                                        for each role

  Virtual Click     https://virtualclickjobs.com/                   Remote opportunity  Verify employer,
  Jobs                                                              source              listing and Malawi
                                                                                        eligibility

  Diaspire          https://jobs.diaspire.app/malawi                Malawi-filtered     Specifically
                                                                    remote jobs         investigate Malawi
                                                                                        eligibility;
                                                                                        verify every
                                                                                        original posting

  Globally Remote   https://www.globallyremotejobs.com/country/mw   Country-filtered    Specifically
  Jobs                                                              remote jobs         investigate Malawi
                                                                                        eligibility;
                                                                                        verify every
                                                                                        original posting

  Jobgether         https://jobgether.com/                          Remote and          Listed once; use
                                                                    location-filtered   its location
                                                                    jobs                filters

  Wellfound         https://wellfound.com/jobs                      Startup recruitment Check hiring
                                                                                        country, equity
                                                                                        and employment
                                                                                        terms

  Upwork            https://www.upwork.com/                         Freelance           Treat projects as
                                                                    marketplace         contracts, not
                                                                                        permanent
                                                                                        employment

  Toptal            https://www.toptal.com/                         Specialist          Selection-based
                                                                    freelance network   network; classify
                                                                                        as contract work

  Consultancy.org   https://www.consultancy.org/                    Consulting-sector   Separate firm
                                                                    directory           profiles and news
                                                                                        from actual
                                                                                        vacancies
  --------------------------------------------------------------------------------------------------------

## 3.5 International relocation, work-permit and sponsorship discovery

  -----------------------------------------------------------------------------------------------------
  Source            URL                                      Source type          Automation notes
  ----------------- ---------------------------------------- -------------------- ---------------------
  Relocate.me       https://relocate.me/                     Relocation-focused   Check
                                                             recruitment          destination-country
                                                                                  sponsorship terms

  Canada Job Bank   https://www.jobbank.gc.ca/               Official Canadian    Identify jobs open to
                                                             job service          foreign candidates;
                                                                                  check LMIA/work
                                                                                  permit details

  UK Find a Job     https://findajob.dwp.gov.uk/             Official UK job      Verify employer
                                                             service              sponsorship and
                                                                                  eligible occupation

  USAJOBS           https://www.usajobs.gov/                 Official US federal  Many roles require US
                                                             jobs                 citizenship; reject
                                                                                  unless eligibility is
                                                                                  explicit

  EURES             https://eures.europa.eu/                 European employment  Many vacancies
                                                             network              prioritise EU/EEA
                                                                                  work rights; verify
                                                                                  non-EU eligibility

  MyVisaJobs        https://www.myvisajobs.com/              US sponsorship       Sponsorship history
                                                             research             is not a job offer or
                                                                                  guarantee of
                                                                                  sponsorship

  Workforce         https://www.workforceaustralia.gov.au/   Official Australian  Verify visa and
  Australia                                                  employment service   work-right
                                                                                  requirements
  -----------------------------------------------------------------------------------------------------

## 3.6 Regional and international institutions: direct career pages

These are employer career sources, not job boards. Monitor them as a
separate source class and search for Malawi, Africa, remote and
international duty stations.

  ----------------------------------------------------------------------------------------------
  Employer                Careers / official website                     Automation notes
  ----------------------- ---------------------------------------------- -----------------------
  African Union           https://au.int/en/careers                      Regional and
                                                                         continental roles

  Africa CDC              https://africacdc.org/                         Search official
                                                                         vacancies and
                                                                         recruitment notices

  Afreximbank             https://www.afreximbank.com/                   Banking, finance,
                                                                         technology and
                                                                         professional roles

  COMESA                  https://www.comesa.int/                        Regional institutional
                                                                         vacancies

  East African Community  https://www.eac.int/                           Regional roles; check
                                                                         member-state and
                                                                         nationality
                                                                         requirements

  SADC                    https://www.sadc.int/                          Regional institutional
                                                                         vacancies

  International           https://www.iom.int/careers                    International and
  Organization for                                                       country-office roles
  Migration                                                              

  GIZ                     https://www.giz.de/en/jobs                     International
                                                                         development and
                                                                         technical cooperation

  British Council         https://careers.britishcouncil.org/            Country and regional
                                                                         roles

  European External       https://www.eeas.europa.eu/                    Delegation and
  Action Service                                                         institutional
                                                                         opportunities

  World Bank              https://www.worldbank.org/en/about/careers     International
                                                                         development and
                                                                         specialist roles

  African Development     https://www.afdb.org/en/about-us/careers       African development and
  Bank                                                                   professional roles

  UNICEF                  https://jobs.unicef.org/                       Country, regional and
                                                                         international roles

  WHO                     https://www.who.int/careers                    Health and technical
                                                                         roles

  USAID                   https://www.usaid.gov/careers                  Check current
                                                                         recruitment status and
                                                                         nationality
                                                                         restrictions

  FHI 360                 https://www.fhi360.org/careers/                Development, health and
                                                                         technical roles

  Clinton Health Access   https://www.clintonhealthaccess.org/careers/   Global health and
  Initiative                                                             technical roles

  Last Mile Health        https://lastmilehealth.org/careers/            Global health and
                                                                         country programme roles

  Save the Children       https://www.savethechildren.net/careers        Country and
                                                                         international roles

  World Vision            https://www.worldvision.org/careers            Country and
                                                                         international roles

  UN Careers              https://careers.un.org/                        UN Secretariat roles

  UNDP                    https://jobs.undp.org/                         Development and
                                                                         programme roles
  ----------------------------------------------------------------------------------------------

------------------------------------------------------------------------

# 4. Search strategy

## 4.1 Search by location

Run separate searches rather than one broad query:

-   Malawi
-   Lilongwe, Malawi
-   Blantyre, Malawi
-   Mzuzu, Malawi
-   Zomba, Malawi
-   Remote --- Africa
-   Remote --- worldwide
-   Remote --- EMEA
-   Remote --- UTC+0 to UTC+3, where relevant
-   Africa-wide
-   International / relocation

Do not infer eligibility from a location label. Capture the employer's
actual hiring-country list.

## 4.2 Search by role family and keywords

Search job titles, synonyms and skill phrases. Avoid relying on exact
title matches alone.

  -----------------------------------------------------------------------
  Role family                         Example search terms
  ----------------------------------- -----------------------------------
  Technology leadership               CTO, Chief Technology Officer, IT
                                      Director, Head of Technology,
                                      Technology Director

  Enterprise and data architecture    Enterprise Architect, Data
                                      Architect, Solutions Architect,
                                      Cloud Architect, Data Platform
                                      Architect

  Data and analytics                  Data Engineering Lead, Analytics
                                      Manager, BI Manager, Data Manager,
                                      Head of Data

  AI and digital transformation       AI Strategy, AI Transformation,
                                      Digital Transformation, Automation
                                      Lead, AI Programme Manager

  Consulting and advisory             Management Consultant, Technology
                                      Consultant, Digital Advisory,
                                      Technical Advisor, Strategy
                                      Consultant

  Programme and project leadership    Programme Director, Programme
                                      Manager, Project Director,
                                      Portfolio Manager, Delivery Lead

  Digital health and health systems   Digital Health, Health Information
                                      Systems, HIS, HMIS, iCHIS, Health
                                      Data, Health Systems Strengthening

  Operations and executive leadership Chief of Staff, Director of
                                      Operations, COO, Executive
                                      Director, Head of Operations

  Research and development            Research Manager, Applied Research,
                                      Monitoring Evaluation and Learning,
                                      MEL, M&E
  -----------------------------------------------------------------------

Use additional keywords from the candidate's current Master Resume and
approved supplementary documents. Do not invent qualifications or add
unsupported skills to search profiles.

## 4.3 Search frequency

Suggested starting schedule; adjust based on source reliability, posting
volume, rate limits and access terms.

  Source group                                   Suggested frequency
  ---------------------------------------------- ---------------------
  Malawi job boards and official vacancy pages   Daily
  LinkedIn and general professional platforms    Daily
  Relief and development platforms               Daily
  Malawi-eligible remote platforms               Daily
  Other international remote boards              2--3 times weekly
  Pan-African recruitment sources                2--3 times weekly
  Direct employer career pages                   2--3 times weekly
  Relocation and visa-focused sources            Weekly

Respect each platform's terms of service, robots rules, authentication
requirements and rate limits. Prefer official feeds, APIs, email alerts
or permitted public pages. Do not bypass CAPTCHAs, paywalls, login
controls or technical restrictions.

------------------------------------------------------------------------

# 5. Vacancy collection: required fields

Store one canonical record per vacancy. Recommended schema:

  -----------------------------------------------------------------------
  Field                               Description
  ----------------------------------- -----------------------------------
  `job_id`                            Internal unique identifier

  `job_title`                         Advertised title

  `employer_name`                     Hiring organisation

  `source_name`                       Board or discovery source

  `source_url`                        URL where the vacancy was
                                      discovered

  `original_job_url`                  Employer's original vacancy or
                                      application URL

  `location_text`                     Advertised location

  `work_mode`                         On-site, hybrid, remote or
                                      field-based

  `eligible_countries`                Explicit countries accepted by
                                      employer

  `malawi_eligible`                   Yes, No, Unclear

  `nationality_requirement`           Citizenship or nationality
                                      restrictions

  `work_authorisation`                Required existing work rights

  `visa_sponsorship`                  Explicitly offered, not offered,
                                      unclear or not applicable

  `relocation_support`                Offered, not offered, unclear or
                                      not applicable

  `employment_type`                   Permanent, fixed-term, temporary,
                                      consultancy, freelance, internship

  `seniority`                         Entry, mid, senior, executive or
                                      unclear

  `job_description`                   Full text, subject to access and
                                      storage permissions

  `required_qualifications`           Extracted mandatory qualifications

  `required_experience`               Required years and type of
                                      experience

  `required_skills`                   Structured skills list

  `salary_text`                       Advertised salary or compensation

  `currency`                          Salary currency, if stated

  `date_posted`                       Original publication date

  `closing_date`                      Application deadline

  `date_discovered`                   Date collected by automation

  `last_verified`                     Last date vacancy was checked

  `vacancy_status`                    Open, closed, expired, paused,
                                      unverified

  `duplicate_group_id`                Links copies of the same vacancy

  `eligibility_evidence`              Exact wording or source reference
                                      supporting eligibility

  `match_score`                       Resume-match score

  `match_explanation`                 Evidence-based rationale

  `review_status`                     New, review, shortlisted, rejected,
                                      approved to apply, applied
  -----------------------------------------------------------------------

Use ISO 8601 dates and timestamps. Preserve the original text where
practical, and distinguish extracted facts from model-generated
interpretation.

# 6. Deduplication rules

A vacancy may appear on several boards. Do not count each copy as a
separate job.

Deduplicate using, in order:

1.  Original employer vacancy URL or requisition ID.
2.  Employer name + normalised job title + location.
3.  Employer name + job title + closing date.
4.  Similarity of job description and publication details.

Keep all discovery sources in a `source_urls` collection, but maintain
one canonical vacancy record.

If two postings appear similar but have different requisition IDs,
locations or closing dates, do not merge automatically. Flag for review.

# 7. Eligibility gate: run before resume scoring

Assign one of these statuses:

  -------------------------------------------------------------------------
  Status                    Meaning                 Action
  ------------------------- ----------------------- -----------------------
  `ELIGIBLE_MALAWI`         Employer explicitly     Continue to resume
                            accepts applicants      scoring
                            residing in Malawi or   
                            lists Malawi            

  `ELIGIBLE_AFRICA`         Employer explicitly     Continue to resume
                            accepts applicants from scoring
                            Africa and Malawi is    
                            included or the country 
                            list is clear           

  `ELIGIBLE_WORLDWIDE`      Employer explicitly     Continue to resume
                            accepts worldwide       scoring
                            applicants, with no     
                            Malawi exclusion        

  `SPONSORSHIP_CONFIRMED`   Employer explicitly     Continue, subject to
                            offers the required     requirements
                            work visa sponsorship   

  `RELOCATION_REQUIRED`     Role requires           Continue
                            relocation and the      
                            candidate's route to    
                            work authorisation is   
                            established             

  `ELIGIBILITY_UNCLEAR`     Evidence is incomplete  Hold for human
                            or ambiguous            verification

  `NOT_ELIGIBLE`            Malawi residents or     Do not shortlist
                            Malawian citizens are   
                            excluded, or required   
                            work rights cannot be   
                            met                     

  `CLOSED_OR_EXPIRED`       Vacancy is closed or    Archive; do not
                            deadline has passed     shortlist
  -------------------------------------------------------------------------

**Evidence hierarchy:**

1.  Original employer vacancy page.
2.  Official employer recruitment portal or written employer
    clarification.
3.  Official government work-authorisation information.
4.  Reputable job-board listing that reproduces explicit employer
    eligibility wording.
5.  Aggregator summaries and search snippets, used only as leads.

Do not mark a role eligible based solely on an aggregator's "remote",
"global" or "Africa" label.

# 8. Resume matching and scoring

Only score vacancies that pass the eligibility gate or are explicitly
held for human verification.

Compare the vacancy against the candidate's read-only Master Resume and
approved supplementary documents.

Suggested 100-point scoring model:

  Dimension                                 Weight
  -------------------------------------- ---------
  Core skills and technical capability          25
  Relevant experience and achievements          20
  Role responsibilities and scope               20
  Seniority and leadership alignment            15
  Education and required credentials            10
  Domain and sector relevance                   10
  **Total**                                **100**

Rules:

-   A mandatory qualification or legal requirement that is not met must
    be flagged separately; a high numerical score cannot override it.
-   Distinguish required skills from preferred skills.
-   Do not invent experience, credentials, achievements, dates or tools.
-   Cite the relevant resume evidence for each major match claim.
-   Identify gaps and distinguish trainable gaps from hard
    disqualifiers.
-   Show the scoring breakdown, not only the final score.

Suggested routing:

  -----------------------------------------------------------------------
  Score / condition                   Action
  ----------------------------------- -----------------------------------
  80--100 and eligibility confirmed   Prepare tailored resume and cover
                                      letter drafts for human review

  70--79                              Human review; tailor only if
                                      strategically justified

  Below 70                            Do not prioritise; retain record if
                                      useful

  Any hard eligibility failure        Reject regardless of score

  Eligibility unclear                 Hold for verification before
                                      tailoring
  -----------------------------------------------------------------------

The 80-point threshold is a workflow threshold, not a guarantee of
interview success or an actual employer ATS score.

# 9. Application preparation and human approval

For roles approved for preparation:

1.  Create a copy of the Master Resume; never overwrite the master.
2.  Tailor only using truthful, supported information.
3.  Preserve accurate employers, titles, dates, qualifications and
    achievements.
4.  Use relevant keywords naturally; do not keyword-stuff.
5.  Draft a role-specific cover letter.
6.  Generate a change summary showing what was tailored and why.
7.  Run consistency checks across resume, cover letter and source
    documents.
8.  Save the job description, source URL, score and generated documents
    together.
9.  Present the package for human review.
10. Do not submit an application until the candidate explicitly approves
    it.

Never enter or store passwords, one-time codes or other authentication
secrets in vacancy records or generated reports.

# 10. Quality control and monitoring

For every search run, report:

-   Sources attempted, successful, blocked and unavailable.
-   Search date and time.
-   Number of raw listings collected.
-   Number of duplicates removed.
-   Number of expired or closed vacancies.
-   Number eligible for Malawi-based applicants.
-   Number requiring eligibility verification.
-   Number rejected due to location, nationality or work-authorisation
    restrictions.
-   Number passing resume-match thresholds.
-   Number requiring human review.

For every vacancy, preserve:

-   Original URL and discovery URL.
-   Date discovered and last verified.
-   Closing date and vacancy status.
-   Eligibility evidence.
-   Job description snapshot or permitted excerpt.
-   Match score and evidence.
-   Human decision and decision date.

Do not silently discard blocked sources. Record the access failure and
use an authorised alternative such as an email alert, official feed or
manual review.

# 11. Source validation and maintenance

The source directory is a starting inventory, not a guarantee that every
URL is active or that every platform has a usable public endpoint.

Before enabling a source in production:

1.  Open the canonical URL and confirm the domain belongs to the named
    service.
2.  Confirm that it currently publishes relevant vacancies.
3.  Identify whether listings are original, syndicated or aggregated.
4.  Identify available search filters, feeds, APIs or email alerts.
5.  Review terms of service and automated-access restrictions.
6.  Test whether Malawi vacancies or Malawi-eligible international roles
    can be found.
7.  Record validation date, method and outcome.
8.  Revalidate broken or low-yield sources periodically.

Suggested source status values:

-   `ACTIVE_VERIFIED`
-   `ACTIVE_LIMITED_ACCESS`
-   `DISCOVERY_ONLY`
-   `REQUIRES_MANUAL_REVIEW`
-   `BROKEN_OR_REDIRECTED`
-   `RETIRED`

Some entries in this directory are search-discovery pages or broad
opportunity directories rather than conventional job boards. They must
not be treated as trusted job feeds without validation.

# 12. Recommended initial implementation order

Implement in waves to control complexity and avoid spending effort on
low-yield sources.

## Wave 1: Malawi and high-value development sources

-   CareerAd Malawi
-   Job Centre Malawi
-   Aganyu
-   Malawi Living Hub
-   OppsMalawi
-   Malawi24
-   ReliefWeb
-   Development Careers
-   Devex
-   LinkedIn Jobs
-   Official Malawi government and commission notices

## Wave 2: Malawi-eligible remote and international sources

-   Diaspire
-   Globally Remote Jobs
-   WorkAfro
-   Virtual Click Jobs
-   Himalayas
-   Working Nomads
-   Jobgether
-   Remote.co
-   We Work Remotely
-   Remote OK
-   Remotive
-   Wellfound

## Wave 3: Pan-African, specialist and direct-employer sources

-   AfricaWork
-   JobnetAfrica
-   Careers in Africa
-   Reconnect Africa
-   CA Global
-   DevelopmentAid
-   Impactpool
-   UNjobs
-   NGO Jobs in Africa
-   African Union
-   Africa CDC
-   COMESA
-   SADC
-   IOM
-   GIZ
-   World Bank
-   African Development Bank
-   UNICEF
-   WHO
-   FHI 360
-   Clinton Health Access Initiative
-   Last Mile Health

## Wave 4: Relocation and additional international sources

-   Relocate.me
-   Canada Job Bank
-   UK Find a Job
-   EURES
-   Workforce Australia
-   MyVisaJobs
-   USAJOBS

------------------------------------------------------------------------

# 13. Final operating principles

1.  **Eligibility before scoring.** Confirm whether a Malawian applicant
    can legally and practically apply before spending time tailoring
    documents.
2.  **Original source first.** Preserve and prefer the employer's own
    vacancy and application URL.
3.  **One vacancy, one record.** Aggregate duplicate copies without
    losing their source history.
4.  **Evidence over assumptions.** Keep the wording that supports
    location, nationality, sponsorship and work-authorisation decisions.
5.  **Master resume is read-only.** Tailored documents are separate
    outputs.
6.  **No fabricated claims.** Every resume and cover-letter statement
    must be supported by source material.
7.  **Human authority.** The system may discover, analyse, score and
    prepare; the candidate approves applications.
8.  **Respect access controls.** Use permitted access methods and do not
    bypass platform restrictions.
9.  **Track freshness.** Recheck open status and closing dates before
    presenting a vacancy as actionable.
10. **Measure source quality.** Prioritise sources by relevant, verified
    and eligible vacancies, not raw listing volume.

**End of document**
