-- Université M'hamed Bougara Boumerdes (UMBB) — Information & Announcement Portal
-- Fictional Sample Dataset for Demonstration (executed by init_db() ONLY when departments table is empty)

INSERT INTO departments (code, name, slug, head_name, building, email, description)
VALUES
    (
        'INFO',
        'Computer Science',
        'computer-science',
        'Prof. Karim Boudiaf',
        'Faculty of Sciences, Block B',
        'info@umbb-demo.dz',
        'Offers Licence and Master programs in software engineering, cloud computing, distributed systems, artificial intelligence, and databases.'
    ),
    (
        'MATH',
        'Mathematics',
        'mathematics',
        'Prof. Samira Benmoussa',
        'Faculty of Sciences, Block A',
        'math@umbb-demo.dz',
        'Focuses on applied mathematics, probability, numerical analysis, optimization, and scientific modeling across undergraduate and graduate tracks.'
    ),
    (
        'ELEC',
        'Electrical & Electronic Engineering',
        'electrical-engineering',
        'Prof. Rachid Khelifi',
        'Engineering Campus, Wing C',
        'elec@umbb-demo.dz',
        'Covers embedded systems, telecommunications, control engineering, robotics, and modern electronic circuit design.'
    ),
    (
        'PHYS',
        'Physics',
        'physics',
        'Prof. Nadia Mansouri',
        'Faculty of Sciences, Physics Pavilion',
        'phys@umbb-demo.dz',
        'Combines fundamental physics, instrumentation, energy materials, and experimental laboratory training for science students.'
    ),
    (
        'CHEM',
        'Chemistry',
        'chemistry',
        'Prof. Youssef Haddad',
        'Faculty of Sciences, Chemistry Block D',
        'chem@umbb-demo.dz',
        'Trains students in analytical chemistry, process engineering, materials synthesis, and sustainable laboratory practices.'
    ),
    (
        'ECON',
        'Economics & Management',
        'economics-management',
        'Prof. Leila Chergui',
        'North Campus, Economics Building',
        'econ@umbb-demo.dz',
        'Explores digital enterprise management, quantitative economics, project governance, and IT service cost analysis.'
    )
ON CONFLICT (code) DO NOTHING;

INSERT INTO announcements (
    title,
    summary,
    body,
    category,
    department_id,
    author,
    is_pinned,
    created_at,
    updated_at
)
VALUES
    (
        'Spring 2026 Academic Calendar & Course Registration Deadlines',
        'Enrollment dates, add/drop windows, and semester exam schedules across UMBB faculties are now confirmed.',
        E'The Office of Academic Affairs has published the confirmed Spring 2026 academic calendar for all faculties at Université M''hamed Bougara Boumerdes (UMBB).\n\nOnline course registration opens Monday at 08:00 for Master (M1/M2) cohorts, followed by Licence cohorts on Wednesday. Any elective or laboratory group adjustments must be submitted before the end of Week 2.\n\nDepartmental pedagogical committees will hold drop-in advising hours throughout registration week in Block A and Block B.',
        'Academic',
        NULL,
        'Office of Academic Affairs',
        TRUE,
        NOW() - INTERVAL '1 day',
        NOW() - INTERVAL '1 day'
    ),
    (
        'UMBB Cloud Computing & Distributed Systems Student Demo Day 2026',
        'Master 1 Computer Science teams will present live containerized and PaaS web application deployments.',
        E'The Department of Computer Science invites students and faculty members to the annual UMBB Cloud Computing Student Demo Day in the Faculty of Sciences Auditorium.\n\nThis semester''s demonstrations focus on dynamic web applications backed by PostgreSQL, virtual machine networking, isolated Docker container architectures, and evidence-based evaluations comparing self-managed infrastructure against managed PaaS platforms.\n\nEach student group will give a concise live walkthrough followed by an open technical discussion.',
        'Event',
        (SELECT id FROM departments WHERE slug = 'computer-science'),
        'Prof. Karim Boudiaf',
        TRUE,
        NOW() - INTERVAL '2 days',
        NOW() - INTERVAL '2 days'
    ),
    (
        'Analytical & Materials Chemistry Lab Research Tracks Open',
        'Applications are open for semester research projects in sustainable catalysis and spectroscopic analysis.',
        E'The Department of Chemistry has announced six student research project tracks for Master candidates during the upcoming semester.\n\nTopics include eco-friendly solvent recovery, polymer characterization, and automated lab data logging using lightweight open-source tools.\n\nInterested students should review the project list posted in Chemistry Block D and contact the lab coordinator before Thursday.',
        'Research',
        (SELECT id FROM departments WHERE slug = 'chemistry'),
        'Prof. Youssef Haddad',
        FALSE,
        NOW() - INTERVAL '3 days',
        NOW() - INTERVAL '3 days'
    ),
    (
        'Updated Embedded Systems & Network Lab Schedules Published',
        'Revised laboratory group assignments and hands-on virtualization workstation slots are now live.',
        E'The Department of Electrical & Electronic Engineering has released updated practical lab timetables for microcontroller interfacing, computer networks, and system administration modules.\n\nStudents enrolled in Engineering Campus Wing C labs should verify their assigned bench numbers and review the pre-lab network connectivity checklist prior to attending.\n\nTeaching assistants will host an open troubleshooting session on Wednesday afternoon in Lab C-104.',
        'Academic',
        (SELECT id FROM departments WHERE slug = 'electrical-engineering'),
        'Prof. Rachid Khelifi',
        FALSE,
        NOW() - INTERVAL '4 days',
        NOW() - INTERVAL '4 days'
    ),
    (
        'Applied Physics & Instrumentation Open Laboratory Afternoon',
        'Explore live optics benches, sensor calibration setups, and student instrumentation prototypes at the Physics Pavilion.',
        E'Students, teachers, and campus visitors are welcome to attend the semester Applied Physics Open Laboratory Afternoon at UMBB.\n\nGraduate teams from the Department of Physics will present precision measurement sensors, solar cell efficiency testbeds, and real-time telemetry dashboards.\n\nNo prior registration is required for campus members; check in at the Physics Pavilion reception desk starting at 13:30.',
        'Event',
        (SELECT id FROM departments WHERE slug = 'physics'),
        'Prof. Nadia Mansouri',
        FALSE,
        NOW() - INTERVAL '5 days',
        NOW() - INTERVAL '5 days'
    ),
    (
        'Scheduled Maintenance for Campus Digital Portal & Library Access',
        'Routine security patching and database maintenance will occur Sunday between 02:00 and 04:00 UTC.',
        E'UMBB IT Services will perform scheduled operating system patching, PostgreSQL index maintenance, and encrypted backup verification this Sunday morning.\n\nBetween 02:00 and 04:00 UTC, campus identity sign-in and online journal archives may experience brief interruptions lasting up to five minutes.\n\nPublic university announcements and departmental information pages will remain available throughout the maintenance window.',
        'Administrative',
        NULL,
        'UMBB IT Services',
        FALSE,
        NOW() - INTERVAL '6 days',
        NOW() - INTERVAL '6 days'
    ),
    (
        'Spring Seminar Series on Optimization & Scientific Computing',
        'Weekly Mathematics department seminars covering numerical algorithms and stochastic modeling resume Wednesday.',
        E'The Department of Mathematics has published the speaker schedule for its Spring colloquium series on optimization, statistical inference, and reproducible scientific computing.\n\nSeminars take place every Wednesday at 15:30 in Faculty of Sciences Block A, Room 201, with lecture notes archived afterward for UMBB students.\n\nMaster students attending for seminar credit should sign the attendance sheet at the end of each session.',
        'Research',
        (SELECT id FROM departments WHERE slug = 'mathematics'),
        'Prof. Samira Benmoussa',
        FALSE,
        NOW() - INTERVAL '8 days',
        NOW() - INTERVAL '8 days'
    ),
    (
        'Capstone Project Mentorship & Cloud Cost Analysis Workshop',
        'Interdisciplinary student teams can register for project planning and cloud service evaluation sessions.',
        E'The Department of Economics & Management is collaborating with science and engineering faculties to host practical workshops on IT project budgeting and cloud hosting trade-offs.\n\nSessions examine free-tier constraints, total cost of ownership between self-hosted infrastructure and managed platforms, and clear technical reporting.\n\nSubmit a short team registration slip at the Economics Building office before the end of the month.',
        'Academic',
        (SELECT id FROM departments WHERE slug = 'economics-management'),
        'Prof. Leila Chergui',
        FALSE,
        NOW() - INTERVAL '10 days',
        NOW() - INTERVAL '10 days'
    );
