"""Database schema, as numbered migrations.

The SQL is deliberately plain so it runs unchanged on SQLite (local) and
PostgreSQL (production): text ids, text timestamps (UTC ISO-8601), integer
flags and JSON stored as text.

TENANCY: every school-owned table carries organization_id. A user whose
role is 'rogue' has no organization; the CHECK on users enforces that
invariant in the database itself, not only in application code."""

ACCOUNT_ROLES = ("student", "instructor", "admin", "rogue", "staff", "parent")


def _widen_user_roles(c, kind: str) -> None:
    """Allow the 'staff' and 'parent' account types on users.role.

    PostgreSQL: drop the old CHECK on role (whatever it was named) and add the
    new one. SQLite cannot alter a CHECK, so the stored table definition is
    edited in place, as SQLite's documentation describes for constraint changes."""
    roles = ", ".join(f"'{r}'" for r in ACCOUNT_ROLES)
    if kind == "postgres":  # pragma: no cover - exercised against PostgreSQL in CI
        c.execute(
            "DO $do$ DECLARE r record; BEGIN "
            "FOR r IN SELECT conname FROM pg_constraint WHERE conrelid = 'users'::regclass "
            "AND contype = 'c' AND position('instructor' in pg_get_constraintdef(oid)) > 0 "
            "AND position('organization_id' in pg_get_constraintdef(oid)) = 0 LOOP "
            "EXECUTE 'ALTER TABLE users DROP CONSTRAINT ' || quote_ident(r.conname); "
            "END LOOP; END $do$"
        )
        c.execute(f"ALTER TABLE users ADD CONSTRAINT users_role_check CHECK (role IN ({roles}))")
        return
    old = "CHECK (role IN ('student', 'instructor', 'admin', 'rogue'))"
    new = f"CHECK (role IN ({roles}))"
    row = c.one("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'users'")
    if not row or old not in row["sql"]:
        return
    version = c.scalar("PRAGMA schema_version")
    c.execute("PRAGMA writable_schema = ON")
    c.execute("UPDATE sqlite_master SET sql = ? WHERE type = 'table' AND name = 'users'",
              (row["sql"].replace(old, new),))
    c.execute(f"PRAGMA schema_version = {int(version) + 1}")
    c.execute("PRAGMA writable_schema = OFF")


MIGRATIONS: list[tuple[str, list]] = [
    (
        "0001_init",
        [
            # ---------------- tenants and people ----------------
            """CREATE TABLE organizations (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                slug TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'active',
                licence_limit INTEGER NOT NULL DEFAULT 2500,
                settings_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )""",
            """CREATE TABLE users (
                id TEXT PRIMARY KEY,
                organization_id TEXT REFERENCES organizations(id),
                role TEXT NOT NULL,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Active',
                level TEXT,
                department TEXT,
                matric TEXT,
                must_change_password INTEGER NOT NULL DEFAULT 0,
                failed_logins INTEGER NOT NULL DEFAULT 0,
                locked_until TEXT,
                created_at TEXT NOT NULL,
                last_login_at TEXT,
                CHECK (role IN ('student', 'instructor', 'admin', 'rogue')),
                CHECK (
                    (role = 'rogue' AND organization_id IS NULL)
                    OR (role <> 'rogue' AND organization_id IS NOT NULL)
                )
            )""",
            "CREATE UNIQUE INDEX ux_users_matric ON users(organization_id, matric) WHERE matric IS NOT NULL",
            "CREATE INDEX ix_users_org ON users(organization_id, role)",
            """CREATE TABLE sessions (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL
            )""",
            "CREATE INDEX ix_sessions_user ON sessions(user_id)",
            """CREATE TABLE login_challenges (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                code_hash TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                consumed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )""",
            # ---------------- courses ----------------
            """CREATE TABLE courses (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                code TEXT NOT NULL,
                title TEXT NOT NULL,
                instructor_id TEXT REFERENCES users(id),
                lessons_total INTEGER NOT NULL DEFAULT 0,
                join_code TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'Published',
                created_at TEXT NOT NULL,
                UNIQUE (organization_id, code)
            )""",
            """CREATE TABLE course_schedule (
                id TEXT PRIMARY KEY,
                course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
                weekday TEXT NOT NULL,
                start_time TEXT NOT NULL,
                room TEXT NOT NULL DEFAULT ''
            )""",
            "CREATE INDEX ix_schedule_course ON course_schedule(course_id)",
            """CREATE TABLE enrollments (
                course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL,
                PRIMARY KEY (course_id, user_id)
            )""",
            "CREATE INDEX ix_enrollments_user ON enrollments(user_id)",
            # ---------------- notes / lessons (Lecture Basics + Basics Thread) ----------------
            """CREATE TABLE notes (
                id TEXT PRIMARY KEY,
                organization_id TEXT REFERENCES organizations(id),
                owner_id TEXT NOT NULL REFERENCES users(id),
                course_id TEXT REFERENCES courses(id) ON DELETE SET NULL,
                kind TEXT NOT NULL DEFAULT 'lesson',
                title TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT '',
                module TEXT NOT NULL DEFAULT '',
                position INTEGER NOT NULL DEFAULT 0,
                body TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft',
                meta_json TEXT NOT NULL DEFAULT '{}',
                engine_note_id TEXT,
                map_json TEXT,
                basics_status TEXT NOT NULL DEFAULT 'none',
                basics_error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""",
            "CREATE INDEX ix_notes_org ON notes(organization_id, course_id)",
            "CREATE INDEX ix_notes_owner ON notes(owner_id)",
            """CREATE TABLE note_comments (
                id TEXT PRIMARY KEY,
                note_id TEXT NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id),
                body TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""",
            """CREATE TABLE note_comment_likes (
                comment_id TEXT NOT NULL REFERENCES note_comments(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                PRIMARY KEY (comment_id, user_id)
            )""",
            """CREATE TABLE note_progress (
                note_id TEXT NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                done INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (note_id, user_id)
            )""",
            # ---------------- tests, submissions ----------------
            """CREATE TABLE tests (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                course_id TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'Test',
                status TEXT NOT NULL DEFAULT 'Draft',
                due_at TEXT,
                created_by TEXT NOT NULL REFERENCES users(id),
                questions_json TEXT NOT NULL DEFAULT '[]',
                settings_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )""",
            "CREATE INDEX ix_tests_org ON tests(organization_id, course_id)",
            """CREATE TABLE submissions (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                test_id TEXT NOT NULL REFERENCES tests(id) ON DELETE CASCADE,
                student_id TEXT NOT NULL REFERENCES users(id),
                status TEXT NOT NULL DEFAULT 'processing',
                integrity TEXT NOT NULL DEFAULT 'None',
                score REAL,
                max_score REAL,
                answers_json TEXT NOT NULL DEFAULT '[]',
                source TEXT NOT NULL DEFAULT 'student',
                uploaded_by TEXT REFERENCES users(id),
                transcription TEXT,
                diagnosis_json TEXT,
                feedback TEXT,
                graded_by TEXT REFERENCES users(id),
                error TEXT,
                submitted_at TEXT NOT NULL,
                graded_at TEXT
            )""",
            "CREATE INDEX ix_submissions_org ON submissions(organization_id, test_id)",
            "CREATE INDEX ix_submissions_student ON submissions(student_id)",
            """CREATE TABLE submission_files (
                id TEXT PRIMARY KEY,
                submission_id TEXT NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
                path TEXT NOT NULL,
                original_name TEXT NOT NULL,
                page_no INTEGER NOT NULL DEFAULT 1,
                question_no INTEGER NOT NULL DEFAULT 1
            )""",
            # ---------------- Basics: units, sets, progress, mastery ----------------
            """CREATE TABLE basics_units (
                unit_id TEXT PRIMARY KEY,
                organization_id TEXT REFERENCES organizations(id),
                owner_id TEXT REFERENCES users(id),
                note_id TEXT REFERENCES notes(id) ON DELETE CASCADE,
                mode TEXT NOT NULL,
                concept TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT '',
                unit_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""",
            "CREATE INDEX ix_units_note ON basics_units(note_id)",
            "CREATE INDEX ix_units_owner ON basics_units(owner_id)",
            """CREATE TABLE basics_sets (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                owner_id TEXT NOT NULL REFERENCES users(id),
                submission_id TEXT NOT NULL REFERENCES submissions(id) ON DELETE CASCADE,
                course_id TEXT REFERENCES courses(id) ON DELETE SET NULL,
                title TEXT NOT NULL,
                exploded_json TEXT,
                created_at TEXT NOT NULL
            )""",
            "CREATE INDEX ix_sets_owner ON basics_sets(owner_id)",
            """CREATE TABLE basics_set_units (
                set_id TEXT NOT NULL REFERENCES basics_sets(id) ON DELETE CASCADE,
                unit_id TEXT NOT NULL REFERENCES basics_units(unit_id) ON DELETE CASCADE,
                position INTEGER NOT NULL,
                role TEXT NOT NULL DEFAULT 'component',
                PRIMARY KEY (set_id, unit_id)
            )""",
            """CREATE TABLE basics_progress (
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                unit_id TEXT NOT NULL REFERENCES basics_units(unit_id) ON DELETE CASCADE,
                phases_done INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (user_id, unit_id)
            )""",
            """CREATE TABLE mastery_attempts (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                unit_id TEXT NOT NULL REFERENCES basics_units(unit_id) ON DELETE CASCADE,
                answer TEXT NOT NULL,
                score REAL NOT NULL,
                mastered INTEGER NOT NULL,
                grade_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""",
            "CREATE INDEX ix_mastery_user ON mastery_attempts(user_id, unit_id)",
            # ---------------- engine state that must survive restarts ----------------
            """CREATE TABLE engine_notes (
                note_id TEXT PRIMARY KEY,
                organization_id TEXT REFERENCES organizations(id),
                owner_id TEXT REFERENCES users(id),
                record_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""",
            # ---------------- communication ----------------
            """CREATE TABLE notifications (
                id TEXT PRIMARY KEY,
                organization_id TEXT REFERENCES organizations(id),
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                body TEXT NOT NULL DEFAULT '',
                kind TEXT NOT NULL DEFAULT 'info',
                is_read INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )""",
            "CREATE INDEX ix_notifications_user ON notifications(user_id, is_read)",
            """CREATE TABLE announcements (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                course_id TEXT REFERENCES courses(id) ON DELETE CASCADE,
                author_id TEXT NOT NULL REFERENCES users(id),
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""",
            """CREATE TABLE audit_log (
                id TEXT PRIMARY KEY,
                organization_id TEXT,
                user_id TEXT,
                action TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )""",
        ],
    ),
    (
        "0002_production",
        [
            # ---------------- durable background jobs ----------------
            """CREATE TABLE jobs (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                ref_id TEXT NOT NULL,
                organization_id TEXT,
                status TEXT NOT NULL DEFAULT 'queued',
                attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 5,
                run_after TEXT NOT NULL,
                locked_by TEXT,
                locked_until TEXT,
                last_error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                CHECK (status IN ('queued', 'running', 'done', 'failed'))
            )""",
            "CREATE INDEX ix_jobs_ready ON jobs(status, run_after)",
            "CREATE INDEX ix_jobs_ref ON jobs(kind, ref_id)",
            # ---------------- abuse protection ----------------
            """CREATE TABLE rate_limits (
                bucket TEXT NOT NULL,
                window_start TEXT NOT NULL,
                hits INTEGER NOT NULL DEFAULT 0,
                expires_at TEXT NOT NULL,
                PRIMARY KEY (bucket, window_start)
            )""",
            "CREATE INDEX ix_rate_limits_expiry ON rate_limits(expires_at)",
            """CREATE TABLE ai_usage (
                scope TEXT NOT NULL,
                day TEXT NOT NULL,
                calls INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (scope, day)
            )""",
            # ---------------- account recovery and remembered devices ----------------
            """CREATE TABLE password_resets (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                token_hash TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                used INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )""",
            "CREATE INDEX ix_password_resets_user ON password_resets(user_id)",
            """CREATE TABLE trusted_devices (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                last_used_at TEXT NOT NULL
            )""",
            "CREATE INDEX ix_trusted_devices_user ON trusted_devices(user_id)",
            "ALTER TABLE sessions ADD COLUMN user_agent TEXT",
            "ALTER TABLE sessions ADD COLUMN ip TEXT",
            # ---------------- uploaded files kept in the database (hosts without a disk) ----------------
            """CREATE TABLE file_blobs (
                id TEXT PRIMARY KEY,
                organization_id TEXT,
                content_type TEXT NOT NULL,
                size INTEGER NOT NULL,
                data {blob} NOT NULL,
                created_at TEXT NOT NULL
            )""",
            "ALTER TABLE submission_files ADD COLUMN storage TEXT NOT NULL DEFAULT 'local'",
            "ALTER TABLE submission_files ADD COLUMN content_type TEXT NOT NULL DEFAULT 'image/jpeg'",
            "ALTER TABLE submission_files ADD COLUMN created_at TEXT",
            # ---------------- integrity: one submission per student per test ----------------
            "CREATE UNIQUE INDEX ux_submissions_one ON submissions(test_id, student_id)",
            # ---------------- indexes for the queries that run on every screen ----------------
            "CREATE INDEX ix_sessions_expiry ON sessions(expires_at)",
            "CREATE INDEX ix_challenges_user ON login_challenges(user_id)",
            "CREATE INDEX ix_challenges_expiry ON login_challenges(expires_at)",
            "CREATE INDEX ix_notifications_recent ON notifications(user_id, created_at)",
            "CREATE INDEX ix_audit_org ON audit_log(organization_id, created_at)",
            "CREATE INDEX ix_units_org ON basics_units(organization_id, created_at)",
            "CREATE INDEX ix_set_units_unit ON basics_set_units(unit_id)",
            "CREATE INDEX ix_mastery_unit ON mastery_attempts(unit_id)",
            "CREATE INDEX ix_comments_note ON note_comments(note_id, created_at)",
            "CREATE INDEX ix_announcements_org ON announcements(organization_id, created_at)",
            "CREATE INDEX ix_tests_course ON tests(course_id)",
            "CREATE INDEX ix_submissions_status ON submissions(organization_id, status)",
            "CREATE INDEX ix_notes_course ON notes(course_id, status)",
            "CREATE INDEX ix_progress_user ON basics_progress(user_id, updated_at)",
            "CREATE INDEX ix_files_submission ON submission_files(submission_id)",
        ],
    ),
    (
        "0003_learner_space",
        [
            # ---------------- a rogue learner's own courses ----------------
            # Rogue learners have no school, so they cannot use `courses` (which
            # belongs to an organization). Their courses live here, owned by them.
            """CREATE TABLE learner_courses (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                code TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""",
            "CREATE INDEX ix_learner_courses_owner ON learner_courses(owner_id, created_at)",
            # a rogue learner's note can sit in one of their courses
            "ALTER TABLE notes ADD COLUMN learner_course_id TEXT REFERENCES learner_courses(id) ON DELETE SET NULL",
            "CREATE INDEX ix_notes_learner_course ON notes(learner_course_id)",
            # ---------------- test scripts a rogue learner uploads for a Basics ----------------
            """CREATE TABLE learner_scripts (
                id TEXT PRIMARY KEY,
                owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                learner_course_id TEXT REFERENCES learner_courses(id) ON DELETE SET NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'processing',
                page_count INTEGER NOT NULL DEFAULT 0,
                guide_count INTEGER NOT NULL DEFAULT 0,
                transcription TEXT,
                diagnosis_json TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                CHECK (status IN ('processing', 'ready', 'failed'))
            )""",
            "CREATE INDEX ix_learner_scripts_owner ON learner_scripts(owner_id, created_at)",
            "CREATE INDEX ix_learner_scripts_course ON learner_scripts(learner_course_id)",
            """CREATE TABLE learner_script_files (
                id TEXT PRIMARY KEY,
                script_id TEXT NOT NULL REFERENCES learner_scripts(id) ON DELETE CASCADE,
                kind TEXT NOT NULL DEFAULT 'page',
                page_no INTEGER NOT NULL DEFAULT 1,
                original_name TEXT NOT NULL,
                storage TEXT NOT NULL DEFAULT 'local',
                path TEXT NOT NULL,
                content_type TEXT NOT NULL DEFAULT 'image/jpeg',
                created_at TEXT NOT NULL,
                CHECK (kind IN ('page', 'guide'))
            )""",
            "CREATE INDEX ix_learner_script_files ON learner_script_files(script_id, kind, page_no)",
            """CREATE TABLE learner_script_units (
                script_id TEXT NOT NULL REFERENCES learner_scripts(id) ON DELETE CASCADE,
                unit_id TEXT NOT NULL REFERENCES basics_units(unit_id) ON DELETE CASCADE,
                position INTEGER NOT NULL,
                role TEXT NOT NULL DEFAULT 'component',
                PRIMARY KEY (script_id, unit_id)
            )""",
            "CREATE INDEX ix_learner_script_units_unit ON learner_script_units(unit_id)",
        ],
    ),
    (
        "0004_video_suggestions",
        [
            # YouTube search results per query, kept for a while so a busy note
            # does not spend the daily YouTube quota again and again.
            """CREATE TABLE video_searches (
                query TEXT PRIMARY KEY,
                results_json TEXT NOT NULL,
                fetched_at TEXT NOT NULL
            )""",
        ],
    ),
    (
        "0005_school_system",
        [
            _widen_user_roles,
            # ---------------- roles and permissions ----------------
            # A role's name is free text chosen by the school; what it may do is
            # permissions_json: {module: level} with level 1 view, 2 edit, 3 approve.
            """CREATE TABLE school_roles (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                template TEXT NOT NULL DEFAULT '',
                permissions_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE (organization_id, name)
            )""",
            # scope: '' whole school, 'section:<name>' or 'class:<class id>'
            """CREATE TABLE staff_roles (
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                role_id TEXT NOT NULL REFERENCES school_roles(id) ON DELETE CASCADE,
                scope TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (user_id, role_id)
            )""",
            "CREATE INDEX ix_staff_roles_role ON staff_roles(role_id)",
            """CREATE TABLE staff_profiles (
                user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                staff_no TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                job_title TEXT NOT NULL DEFAULT '',
                employment_type TEXT NOT NULL DEFAULT 'Full-time',
                date_employed TEXT NOT NULL DEFAULT '',
                next_of_kin TEXT NOT NULL DEFAULT '',
                bank_name TEXT NOT NULL DEFAULT '',
                bank_account TEXT NOT NULL DEFAULT '',
                basic_salary_kobo INTEGER NOT NULL DEFAULT 0,
                allowances_json TEXT NOT NULL DEFAULT '[]',
                deductions_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""",
            "CREATE INDEX ix_staff_profiles_org ON staff_profiles(organization_id)",
            # ---------------- parents ----------------
            """CREATE TABLE guardians (
                parent_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                student_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                relation TEXT NOT NULL DEFAULT 'Parent',
                phone TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                PRIMARY KEY (parent_id, student_id)
            )""",
            "CREATE INDEX ix_guardians_student ON guardians(student_id)",
            # ---------------- classes and terms ----------------
            """CREATE TABLE school_classes (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                name TEXT NOT NULL,
                section TEXT NOT NULL DEFAULT '',
                form_teacher_id TEXT REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL,
                UNIQUE (organization_id, name)
            )""",
            """CREATE TABLE class_students (
                class_id TEXT NOT NULL REFERENCES school_classes(id) ON DELETE CASCADE,
                student_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                PRIMARY KEY (class_id, student_id)
            )""",
            "CREATE INDEX ix_class_students_student ON class_students(student_id)",
            """CREATE TABLE terms (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                session TEXT NOT NULL,
                name TEXT NOT NULL,
                starts_on TEXT NOT NULL DEFAULT '',
                ends_on TEXT NOT NULL DEFAULT '',
                is_current INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                UNIQUE (organization_id, session, name)
            )""",
            # ---------------- fees and payments (money in kobo) ----------------
            """CREATE TABLE fee_items (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                term_id TEXT NOT NULL REFERENCES terms(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                amount_kobo INTEGER NOT NULL,
                class_id TEXT REFERENCES school_classes(id) ON DELETE CASCADE,
                section TEXT NOT NULL DEFAULT '',
                optional INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                CHECK (amount_kobo >= 0)
            )""",
            "CREATE INDEX ix_fee_items_term ON fee_items(term_id)",
            """CREATE TABLE invoices (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                term_id TEXT NOT NULL REFERENCES terms(id),
                student_id TEXT NOT NULL REFERENCES users(id),
                number TEXT NOT NULL,
                total_kobo INTEGER NOT NULL DEFAULT 0,
                discount_kobo INTEGER NOT NULL DEFAULT 0,
                paid_kobo INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'unpaid',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE (term_id, student_id),
                UNIQUE (organization_id, number),
                CHECK (status IN ('unpaid', 'part', 'paid', 'void'))
            )""",
            "CREATE INDEX ix_invoices_student ON invoices(student_id)",
            """CREATE TABLE invoice_lines (
                id TEXT PRIMARY KEY,
                invoice_id TEXT NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
                kind TEXT NOT NULL DEFAULT 'fee',
                label TEXT NOT NULL,
                amount_kobo INTEGER NOT NULL,
                fee_item_id TEXT REFERENCES fee_items(id) ON DELETE SET NULL,
                status TEXT NOT NULL DEFAULT 'active',
                requested_by TEXT REFERENCES users(id),
                approved_by TEXT REFERENCES users(id),
                created_at TEXT NOT NULL,
                CHECK (kind IN ('fee', 'discount')),
                CHECK (status IN ('active', 'pending', 'rejected')),
                CHECK (amount_kobo >= 0)
            )""",
            "CREATE INDEX ix_invoice_lines_invoice ON invoice_lines(invoice_id)",
            """CREATE TABLE payments (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                invoice_id TEXT NOT NULL REFERENCES invoices(id),
                student_id TEXT NOT NULL REFERENCES users(id),
                amount_kobo INTEGER NOT NULL,
                method TEXT NOT NULL,
                reference TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                receipt_no TEXT,
                payer TEXT NOT NULL DEFAULT '',
                recorded_by TEXT REFERENCES users(id),
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                paid_at TEXT,
                UNIQUE (organization_id, reference),
                CHECK (amount_kobo > 0),
                CHECK (status IN ('pending', 'success', 'failed', 'reversed')),
                CHECK (method IN ('cash', 'pos', 'transfer', 'cheque', 'paystack'))
            )""",
            "CREATE INDEX ix_payments_invoice ON payments(invoice_id)",
            "CREATE INDEX ix_payments_org_time ON payments(organization_id, created_at)",
            # ---------------- spending and salaries ----------------
            """CREATE TABLE expenses (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'General',
                department TEXT NOT NULL DEFAULT '',
                amount_kobo INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                note TEXT NOT NULL DEFAULT '',
                requested_by TEXT NOT NULL REFERENCES users(id),
                decided_by TEXT REFERENCES users(id),
                created_at TEXT NOT NULL,
                decided_at TEXT,
                CHECK (amount_kobo > 0),
                CHECK (status IN ('pending', 'approved', 'rejected', 'paid'))
            )""",
            "CREATE INDEX ix_expenses_org ON expenses(organization_id, status)",
            """CREATE TABLE payroll_runs (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                month TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft',
                total_net_kobo INTEGER NOT NULL DEFAULT 0,
                created_by TEXT NOT NULL REFERENCES users(id),
                approved_by TEXT REFERENCES users(id),
                created_at TEXT NOT NULL,
                UNIQUE (organization_id, month),
                CHECK (status IN ('draft', 'approved', 'paid'))
            )""",
            """CREATE TABLE payslips (
                id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES payroll_runs(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL REFERENCES users(id),
                gross_kobo INTEGER NOT NULL,
                deductions_kobo INTEGER NOT NULL,
                net_kobo INTEGER NOT NULL,
                lines_json TEXT NOT NULL DEFAULT '[]',
                UNIQUE (run_id, user_id)
            )""",
            # ---------------- academic administration ----------------
            """CREATE TABLE attendance (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                class_id TEXT NOT NULL REFERENCES school_classes(id) ON DELETE CASCADE,
                student_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                day TEXT NOT NULL,
                status TEXT NOT NULL,
                marked_by TEXT REFERENCES users(id),
                created_at TEXT NOT NULL,
                UNIQUE (class_id, student_id, day),
                CHECK (status IN ('present', 'absent', 'late', 'excused'))
            )""",
            "CREATE INDEX ix_attendance_student ON attendance(student_id, day)",
            """CREATE TABLE results (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                term_id TEXT NOT NULL REFERENCES terms(id) ON DELETE CASCADE,
                class_id TEXT NOT NULL REFERENCES school_classes(id) ON DELETE CASCADE,
                student_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                subject TEXT NOT NULL,
                ca_score REAL,
                exam_score REAL,
                total REAL,
                grade TEXT NOT NULL DEFAULT '',
                entered_by TEXT REFERENCES users(id),
                updated_at TEXT NOT NULL,
                UNIQUE (term_id, student_id, subject)
            )""",
            "CREATE INDEX ix_results_class ON results(term_id, class_id)",
            """CREATE TABLE report_cards (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                term_id TEXT NOT NULL REFERENCES terms(id) ON DELETE CASCADE,
                student_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                teacher_comment TEXT NOT NULL DEFAULT '',
                principal_comment TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'draft',
                updated_at TEXT NOT NULL,
                UNIQUE (term_id, student_id),
                CHECK (status IN ('draft', 'published'))
            )""",
            # ---------------- everything else: one flexible table ----------------
            # Admissions, leave, inventory, library, welfare, boarding, transport,
            # gate log, maintenance and timetable entries. Each module's fields are
            # defined in app/school/modules.py; common ones are columns so they can
            # be filtered and scoped.
            """CREATE TABLE school_records (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                module TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT '',
                student_id TEXT REFERENCES users(id) ON DELETE SET NULL,
                user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
                class_id TEXT REFERENCES school_classes(id) ON DELETE SET NULL,
                day TEXT NOT NULL DEFAULT '',
                amount_kobo INTEGER NOT NULL DEFAULT 0,
                data_json TEXT NOT NULL DEFAULT '{}',
                created_by TEXT REFERENCES users(id) ON DELETE SET NULL,
                decided_by TEXT REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""",
            "CREATE INDEX ix_school_records_module ON school_records(organization_id, module, status)",
            "CREATE INDEX ix_school_records_student ON school_records(student_id)",
            "CREATE INDEX ix_audit_org_time ON audit_log(organization_id, created_at)",
        ],
    ),
    (
        "0006_university",
        [
            # A school is either a secondary school or a university; the type
            # lives in organizations.settings_json ("institution"). University
            # students are grouped by department and level ("CSC 200L"), using
            # the same school_classes table, with the faculty in `section`.
            "ALTER TABLE school_classes ADD COLUMN department TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE school_classes ADD COLUMN level TEXT NOT NULL DEFAULT ''",
            """CREATE TABLE departments (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                name TEXT NOT NULL,
                code TEXT NOT NULL DEFAULT '',
                faculty TEXT NOT NULL DEFAULT '',
                programme TEXT NOT NULL DEFAULT '',
                duration_years INTEGER NOT NULL DEFAULT 4,
                created_at TEXT NOT NULL,
                UNIQUE (organization_id, name)
            )""",
            # Matric number, department and level stay on users (they predate
            # the school system); the rest of a student's academic record is here.
            """CREATE TABLE student_profiles (
                user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                programme TEXT NOT NULL DEFAULT '',
                entry_session TEXT NOT NULL DEFAULT '',
                entry_mode TEXT NOT NULL DEFAULT '',
                academic_status TEXT NOT NULL DEFAULT 'Active',
                adviser_id TEXT REFERENCES users(id) ON DELETE SET NULL,
                updated_at TEXT NOT NULL
            )""",
            # "courses" already holds Basics learning courses; these are the
            # registrable, credit-bearing ones (CSC 201, 3 units).
            """CREATE TABLE academic_courses (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                code TEXT NOT NULL,
                title TEXT NOT NULL,
                units INTEGER NOT NULL DEFAULT 3,
                department TEXT NOT NULL DEFAULT '',
                level TEXT NOT NULL DEFAULT '',
                semester TEXT NOT NULL DEFAULT 'First',
                kind TEXT NOT NULL DEFAULT 'Core',
                lecturer_id TEXT REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL,
                UNIQUE (organization_id, code),
                CHECK (units >= 0 AND units <= 30),
                CHECK (semester IN ('First', 'Second', 'Both')),
                CHECK (kind IN ('Core', 'Elective', 'Required'))
            )""",
            "CREATE INDEX ix_academic_courses_dept ON academic_courses(organization_id, department, level)",
            """CREATE TABLE course_registrations (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                term_id TEXT NOT NULL REFERENCES terms(id) ON DELETE CASCADE,
                student_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                course_id TEXT NOT NULL REFERENCES academic_courses(id) ON DELETE CASCADE,
                carryover INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending',
                decided_by TEXT REFERENCES users(id) ON DELETE SET NULL,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE (term_id, student_id, course_id),
                CHECK (status IN ('pending', 'approved', 'rejected'))
            )""",
            "CREATE INDEX ix_course_reg_course ON course_registrations(term_id, course_id)",
            "CREATE INDEX ix_course_reg_student ON course_registrations(student_id)",
            # One result sheet per course per semester moves through
            # draft -> submitted -> department -> faculty -> senate (released).
            """CREATE TABLE result_sheets (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                term_id TEXT NOT NULL REFERENCES terms(id) ON DELETE CASCADE,
                course_id TEXT NOT NULL REFERENCES academic_courses(id) ON DELETE CASCADE,
                stage TEXT NOT NULL DEFAULT 'draft',
                history_json TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT NOT NULL,
                UNIQUE (term_id, course_id),
                CHECK (stage IN ('draft', 'submitted', 'department', 'faculty', 'senate'))
            )""",
            """CREATE TABLE course_results (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                term_id TEXT NOT NULL REFERENCES terms(id) ON DELETE CASCADE,
                course_id TEXT NOT NULL REFERENCES academic_courses(id) ON DELETE CASCADE,
                student_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                ca_score REAL,
                exam_score REAL,
                total REAL,
                grade TEXT NOT NULL DEFAULT '',
                grade_point REAL NOT NULL DEFAULT 0,
                units INTEGER NOT NULL DEFAULT 0,
                entered_by TEXT REFERENCES users(id) ON DELETE SET NULL,
                updated_at TEXT NOT NULL,
                UNIQUE (term_id, course_id, student_id)
            )""",
            "CREATE INDEX ix_course_results_student ON course_results(student_id)",
            """CREATE TABLE course_attendance (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                term_id TEXT NOT NULL REFERENCES terms(id) ON DELETE CASCADE,
                course_id TEXT NOT NULL REFERENCES academic_courses(id) ON DELETE CASCADE,
                student_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                day TEXT NOT NULL,
                status TEXT NOT NULL,
                marked_by TEXT REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL,
                UNIQUE (course_id, student_id, day),
                CHECK (status IN ('present', 'absent', 'late', 'excused'))
            )""",
            "CREATE INDEX ix_course_attendance ON course_attendance(term_id, course_id)",
        ],
    ),
    (
        "0007_pilot_ready",
        [
            # Small key/value store that survives a full reset (see services/reset.py).
            """CREATE TABLE app_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )""",
            # Fees: flat, per registered credit unit, or tied to one course; optionally
            # limited to a department and/or level (universities).
            "ALTER TABLE fee_items ADD COLUMN basis TEXT NOT NULL DEFAULT 'flat'",
            "ALTER TABLE fee_items ADD COLUMN course_id TEXT REFERENCES academic_courses(id) ON DELETE CASCADE",
            "ALTER TABLE fee_items ADD COLUMN department TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE fee_items ADD COLUMN level TEXT NOT NULL DEFAULT ''",
            # Each catalogue course has one teaching space (notes, tests, submissions).
            "ALTER TABLE academic_courses ADD COLUMN lms_course_id TEXT REFERENCES courses(id) ON DELETE SET NULL",
            # Question bank: the school's own past exams, and exam-prep (WAEC/NECO/JAMB) questions.
            """CREATE TABLE bank_questions (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                bank TEXT NOT NULL DEFAULT 'school',
                exam TEXT NOT NULL DEFAULT '',
                subject TEXT NOT NULL,
                year TEXT NOT NULL DEFAULT '',
                session_label TEXT NOT NULL DEFAULT '',
                class_id TEXT REFERENCES school_classes(id) ON DELETE SET NULL,
                course_id TEXT REFERENCES academic_courses(id) ON DELETE SET NULL,
                kind TEXT NOT NULL DEFAULT 'mcq',
                body TEXT NOT NULL,
                options_json TEXT NOT NULL DEFAULT '[]',
                answer TEXT NOT NULL DEFAULT '',
                explanation TEXT NOT NULL DEFAULT '',
                marks REAL NOT NULL DEFAULT 1,
                created_by TEXT REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL,
                CHECK (bank IN ('school', 'exam')),
                CHECK (kind IN ('mcq', 'theory'))
            )""",
            "CREATE INDEX ix_bank_questions ON bank_questions(organization_id, bank, subject, year)",
            """CREATE TABLE practice_attempts (
                id TEXT PRIMARY KEY,
                organization_id TEXT NOT NULL REFERENCES organizations(id),
                student_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                question_ids_json TEXT NOT NULL DEFAULT '[]',
                answers_json TEXT NOT NULL DEFAULT '{}',
                score REAL,
                max_score REAL,
                review_json TEXT NOT NULL DEFAULT '[]',
                submission_id TEXT REFERENCES submissions(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL,
                submitted_at TEXT
            )""",
            "CREATE INDEX ix_practice_student ON practice_attempts(student_id, created_at)",
        ],
    ),
    (
        "0008_class_courses",
        [
            # A secondary school's course (a subject taught to one class): the class's
            # students are enrolled automatically, now and when they join the class later.
            "ALTER TABLE courses ADD COLUMN school_class_id TEXT REFERENCES school_classes(id) ON DELETE SET NULL",
        ],
    ),
    (
        "0009_terms_for_courses",
        [
            # A test belongs to the term it was set in, so CA counts only that term's work.
            "ALTER TABLE tests ADD COLUMN term_id TEXT REFERENCES terms(id) ON DELETE SET NULL",
            # A student who left a course (moved class, or a new semester without registering
            # for it again) keeps their past work but drops out of the course's current lists.
            "ALTER TABLE enrollments ADD COLUMN ended_at TEXT",
        ],
    ),
    (
        "0010_payroll_transfers",
        [
            # Paying salaries through Paystack Transfers: each payslip remembers the
            # name the bank holds for the account, the transfer it was sent as, and how it went.
            "ALTER TABLE payslips ADD COLUMN account_name TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE payslips ADD COLUMN pay_status TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE payslips ADD COLUMN pay_reference TEXT",
            "ALTER TABLE payslips ADD COLUMN pay_attempts INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE payslips ADD COLUMN recipient_code TEXT",
            "ALTER TABLE payslips ADD COLUMN pay_error TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE payslips ADD COLUMN paid_at TEXT",
            "CREATE INDEX ix_payslips_reference ON payslips(pay_reference)",
        ],
    ),
]
