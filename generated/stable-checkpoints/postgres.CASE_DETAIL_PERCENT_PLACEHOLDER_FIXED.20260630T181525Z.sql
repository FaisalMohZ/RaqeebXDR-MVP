--
-- PostgreSQL database dump
--

\restrict QTVCbBEUdR7md7ag5crjNdY2HoE2eZ7gm04zJC9oo845srvRXDNaaolKdlVcGJi

-- Dumped from database version 16.14
-- Dumped by pg_dump version 16.14

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: alert_assignments; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.alert_assignments (
    assignment_id text NOT NULL,
    alert_id text NOT NULL,
    assigned_to text NOT NULL,
    assigned_by text NOT NULL,
    assigned_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.alert_assignments OWNER TO raqeeb;

--
-- Name: alert_workflow_state; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.alert_workflow_state (
    alert_id text NOT NULL,
    status text NOT NULL,
    assigned_to text,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    version integer DEFAULT 1 NOT NULL
);


ALTER TABLE public.alert_workflow_state OWNER TO raqeeb;

--
-- Name: analysts; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.analysts (
    analyst_id text NOT NULL,
    name text NOT NULL,
    role text NOT NULL,
    active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.analysts OWNER TO raqeeb;

--
-- Name: case_alerts; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.case_alerts (
    case_id text NOT NULL,
    alert_id text NOT NULL,
    linked_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.case_alerts OWNER TO raqeeb;

--
-- Name: case_evidence; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.case_evidence (
    evidence_id text NOT NULL,
    case_id text NOT NULL,
    evidence_type text NOT NULL,
    title text NOT NULL,
    description text,
    source_uri text,
    sha256 text,
    collected_by text NOT NULL,
    collected_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.case_evidence OWNER TO raqeeb;

--
-- Name: case_evidence_registry; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.case_evidence_registry (
    evidence_id text NOT NULL,
    case_id text NOT NULL,
    alert_id text NOT NULL,
    evidence_type text NOT NULL,
    title text NOT NULL,
    description text,
    created_by text,
    created_at timestamp with time zone NOT NULL
);


ALTER TABLE public.case_evidence_registry OWNER TO raqeeb;

--
-- Name: case_workflow_state; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.case_workflow_state (
    case_id text NOT NULL,
    status text NOT NULL,
    assigned_to text,
    severity text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    title text,
    priority text,
    source_alert_id text,
    version integer DEFAULT 1 NOT NULL,
    explicit_case boolean DEFAULT false NOT NULL,
    case_status text,
    requested_by text,
    owner_role text
);


ALTER TABLE public.case_workflow_state OWNER TO raqeeb;

--
-- Name: compliance_evaluations; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.compliance_evaluations (
    evaluation_id text NOT NULL,
    framework text NOT NULL,
    scope text NOT NULL,
    status text NOT NULL,
    score numeric NOT NULL,
    passed_controls integer NOT NULL,
    partial_controls integer NOT NULL,
    failed_controls integer NOT NULL,
    results text NOT NULL,
    created_by text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.compliance_evaluations OWNER TO raqeeb;

--
-- Name: lifecycle_snapshots; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.lifecycle_snapshots (
    snapshot_id text NOT NULL,
    total_indices integer NOT NULL,
    total_docs bigint NOT NULL,
    total_store_bytes bigint NOT NULL,
    hot_days integer NOT NULL,
    warm_days integer NOT NULL,
    cold_days integer NOT NULL,
    estimated_monthly_growth_bytes bigint NOT NULL,
    recommendations text NOT NULL,
    created_by text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.lifecycle_snapshots OWNER TO raqeeb;

--
-- Name: ml_feedback; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.ml_feedback (
    feedback_id text NOT NULL,
    finding_id text,
    alert_id text,
    label text NOT NULL,
    reason text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.ml_feedback OWNER TO raqeeb;

--
-- Name: ml_feedback_queue; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.ml_feedback_queue (
    feedback_id text NOT NULL,
    alert_id text NOT NULL,
    case_id text,
    rule_id text,
    source_review_id text,
    analyst_label text NOT NULL,
    approved_by text,
    reason text,
    comment text,
    status text NOT NULL,
    created_at timestamp with time zone NOT NULL
);


ALTER TABLE public.ml_feedback_queue OWNER TO raqeeb;

--
-- Name: ml_training_runs; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.ml_training_runs (
    run_id text NOT NULL,
    trigger_type text NOT NULL,
    triggered_by text NOT NULL,
    status text NOT NULL,
    model_name text,
    model_version_before text,
    model_version_after text,
    feedback_count integer NOT NULL,
    true_positive_count integer NOT NULL,
    false_positive_count integer NOT NULL,
    validation_status text NOT NULL,
    promotion_status text NOT NULL,
    created_at timestamp with time zone NOT NULL
);


ALTER TABLE public.ml_training_runs OWNER TO raqeeb;

--
-- Name: response_actions; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.response_actions (
    action_id text NOT NULL,
    case_id text NOT NULL,
    playbook_id text NOT NULL,
    action_type text NOT NULL,
    title text NOT NULL,
    description text,
    status text NOT NULL,
    requested_by text NOT NULL,
    approved_by text,
    approval_status text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    executed_at timestamp with time zone
);


ALTER TABLE public.response_actions OWNER TO raqeeb;

--
-- Name: response_approvals; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.response_approvals (
    approval_id text NOT NULL,
    action_id text NOT NULL,
    case_id text NOT NULL,
    decision text NOT NULL,
    approver text NOT NULL,
    reason text,
    decided_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.response_approvals OWNER TO raqeeb;

--
-- Name: response_governance; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.response_governance (
    governance_id text NOT NULL,
    action_id text NOT NULL,
    case_id text NOT NULL,
    control text NOT NULL,
    decision text NOT NULL,
    actor text NOT NULL,
    details text,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.response_governance OWNER TO raqeeb;

--
-- Name: soc_lead_return_notes; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.soc_lead_return_notes (
    note_id text NOT NULL,
    alert_id text NOT NULL,
    case_id text,
    returned_to text NOT NULL,
    returned_by text NOT NULL,
    reason text,
    comment text,
    created_at timestamp with time zone NOT NULL
);


ALTER TABLE public.soc_lead_return_notes OWNER TO raqeeb;

--
-- Name: soc_lead_reviews; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.soc_lead_reviews (
    review_id text NOT NULL,
    alert_id text NOT NULL,
    case_id text,
    rule_id text,
    review_type text NOT NULL,
    requested_by text,
    reviewed_by text,
    review_status text NOT NULL,
    decision text NOT NULL,
    label text,
    reason text,
    comment text,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


ALTER TABLE public.soc_lead_reviews OWNER TO raqeeb;

--
-- Name: suppression_candidates; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.suppression_candidates (
    candidate_id text NOT NULL,
    alert_id text NOT NULL,
    rule_id text,
    reason text,
    proposed_by text,
    approved_by text,
    status text NOT NULL,
    created_at timestamp with time zone NOT NULL
);


ALTER TABLE public.suppression_candidates OWNER TO raqeeb;

--
-- Name: suppression_rules; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.suppression_rules (
    suppression_id text NOT NULL,
    scope text NOT NULL,
    criteria jsonb NOT NULL,
    active boolean DEFAULT true NOT NULL,
    hit_count integer DEFAULT 0 NOT NULL,
    last_hit_at timestamp with time zone,
    expires_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.suppression_rules OWNER TO raqeeb;

--
-- Name: tuning_recommendations; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.tuning_recommendations (
    recommendation_id text NOT NULL,
    rule_id text NOT NULL,
    reason text NOT NULL,
    patch_path text,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.tuning_recommendations OWNER TO raqeeb;

--
-- Name: workflow_notes; Type: TABLE; Schema: public; Owner: raqeeb
--

CREATE TABLE public.workflow_notes (
    note_id text NOT NULL,
    target_id text NOT NULL,
    author text NOT NULL,
    note text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.workflow_notes OWNER TO raqeeb;

--
-- Data for Name: alert_assignments; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.alert_assignments (assignment_id, alert_id, assigned_to, assigned_by, assigned_at) FROM stdin;
ASN-156fe4703fe8aa61	RXDR-ALERT-90C20A8C	l1-analyst-01	soc-lead-01	2026-06-20 19:11:37.734181+00
ASN-b610d9ceb677d845	RXDR-ALERT-90C20A8C	l1-analyst-01	soc-lead-01	2026-06-20 19:15:06.7364+00
ASN-0909f9dd822a1760	RXDR-ALERT-DD16171A	l1-analyst-01	soc-lead-01	2026-06-20 19:16:17.882909+00
ASN-bebe7a69e78cc755	RXDR-ALERT-90C20A8C	l1-analyst-01	soc-lead-01	2026-06-22 11:13:48.493106+00
ASN-ce44921ee49fd76c	RXDR-ALERT-90C20A8C	l2-analyst-01	soc-lead-01	2026-06-22 11:13:52.980013+00
ASN-7ba8e9373bc29ba8	RXDR-ALERT-3D59C194	l1-analyst-01	system	2026-06-23 05:05:39.062548+00
ASN-4dea8b1ebd797c24	RXDR-ALERT-AA963AAA	l1-analyst-01	system	2026-06-23 06:40:20.605752+00
ASN-bc7452857f040c04	RXDR-ALERT-64EAC96E	l1-analyst-01	system	2026-06-23 07:21:15.712735+00
ASN-7dcd8f9f5a13ce0d	RXDR-ALERT-BF761B85	l1-analyst-01	dashboard-ui	2026-06-23 07:54:06.211141+00
ASN-2725dd100cb38ad0	RXDR-ALERT-8D007DB8	l1-analyst-01	system	2026-06-23 09:29:43.785203+00
\.


--
-- Data for Name: alert_workflow_state; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.alert_workflow_state (alert_id, status, assigned_to, updated_at, version) FROM stdin;
RXDR-ALERT-2FC9089C	resolved	\N	2026-06-27 18:54:12.612393+00	2
RXDR-ALERT-6E0909F1	resolved	\N	2026-06-28 03:15:57.913971+00	1
RXDR-ALERT-DD16171A	investigating	l1-analyst-01	2026-06-20 19:18:02.762399+00	3
RXDR-ALERT-3D59C194	investigating	l1-analyst-01	2026-06-23 05:05:39.108054+00	3
RXDR-ALERT-64EAC96E	resolved	l1-analyst-01	2026-06-23 07:21:15.712735+00	3
RXDR-ALERT-AAE3539E	resolved	\N	2026-06-30 09:40:50.298965+00	1
RXDR-ALERT-A84354E1	resolved	\N	2026-06-29 12:19:42.20692+00	1
RXDR-ALERT-87E92C5B	resolved	l2-analyst-01	2026-06-30 09:50:32.726016+00	2
RXDR-ALERT-3488BDF6	resolved	l2-analyst-01	2026-06-29 17:58:47.658908+00	44
RXDR-ALERT-2651F85B	resolved	\N	2026-06-30 09:58:08.464988+00	1
RXDR-ALERT-A46B8554	resolved	l2-analyst-01	2026-06-29 17:59:59.804759+00	2
RXDR-ALERT-BF761B85	new	l1-analyst-01	2026-06-23 13:20:31.690713+00	4
RXDR-ALERT-5E23837E	new	\N	2026-06-23 13:28:06.400902+00	2
RXDR-ALERT-AA963AAA	new	l1-analyst-01	2026-06-23 13:28:10.853837+00	4
RXDR-ALERT-413E96DC	new	\N	2026-06-23 17:22:55.071588+00	1
RXDR-ALERT-1C07BA23	escalated	l2-analyst-01	2026-06-29 18:01:36.912697+00	5
RXDR-ALERT-3FC662C4	resolved	\N	2026-06-30 11:44:20.994456+00	1
RXDR-ALERT-739781E5	resolved	l2-analyst-01	2026-06-29 18:18:47.539863+00	5
RXDR-ALERT-4BBA1D82	resolved	\N	2026-06-30 04:44:28.303071+00	1
RXDR-ALERT-CAC5C89A	resolved	\N	2026-06-30 04:45:45.313894+00	1
RXDR-ALERT-6FDCFCBA	resolved	\N	2026-06-30 04:46:15.675777+00	1
RXDR-ALERT-33E91FE6	investigating	l2-analyst-01	2026-06-30 11:44:32.944075+00	4
RXDR-ALERT-78562448	investigating	l2-analyst-01	2026-06-30 11:44:39.865284+00	4
RXDR-ALERT-F22D536C	escalated	l2-analyst-01	2026-06-28 09:26:08.985221+00	1
RXDR-ALERT-D820B766	escalated	l2-analyst-01	2026-06-28 09:26:25.613671+00	2
RXDR-ALERT-BF7584F1	resolved	l1-analyst-01	2026-06-30 07:38:21.854956+00	9
RXDR-ALERT-BDA5CBAD	assigned	l1-analyst-01	2026-06-29 07:29:08.763787+00	9
RXDR-ALERT-40713796	resolved	l1-analyst-01	2026-06-26 12:13:16.946425+00	15
RXDR-ALERT-D7205A0F	resolved	l2-analyst-01	2026-06-30 07:38:50.091954+00	2
RXDR-ALERT-4AADA233	resolved	l1-analyst-01	2026-06-26 12:18:41.428815+00	9
RXDR-ALERT-8C096827	investigating	l1-analyst-01	2026-06-29 07:29:22.069665+00	7
RXDR-ALERT-D0428198	resolved	\N	2026-06-27 06:30:37.51576+00	3
RXDR-ALERT-BB11804E	escalated	l2-analyst-01	2026-06-27 06:38:39.817191+00	1
RXDR-ALERT-49328BAD	investigating	l1-analyst-01	2026-06-29 07:29:33.670994+00	2
RXDR-ALERT-8D007DB8	investigating	l1-analyst-01	2026-06-27 06:47:25.495847+00	11
RXDR-ALERT-5539E49F	investigating	l1-analyst-01	2026-06-27 13:03:45.686158+00	5
RXDR-ALERT-E9BCD8A7	resolved	l1-analyst-01	2026-06-27 16:40:08.494913+00	4
RXDR-ALERT-2EE1EDE8	resolved	l1-analyst-01	2026-06-27 17:51:44.679407+00	3
RXDR-ALERT-B18DB35D	resolved	\N	2026-06-27 17:59:53.606282+00	2
RXDR-ALERT-C1881745	resolved	l2-analyst-01	2026-06-30 07:39:50.836661+00	2
RXDR-ALERT-2A3CE315	resolved	l1-analyst-01	2026-06-27 18:14:18.353271+00	3
RXDR-ALERT-D24B7E9B	investigating	\N	2026-06-27 18:35:45.575075+00	1
RXDR-ALERT-1131FDCF	resolved	\N	2026-06-27 18:35:58.27588+00	2
RXDR-ALERT-8447B355	resolved	l1-analyst-01	2026-06-28 17:36:52.090466+00	4
RXDR-ALERT-3D985D69	investigating	l2-analyst-01	2026-06-30 11:44:46.522995+00	5
RXDR-ALERT-EEA54797	resolved	l2-analyst-01	2026-06-30 07:42:43.568753+00	3
RXDR-ALERT-CF49F6A0	resolved	l1-analyst-01	2026-06-28 17:50:00.036318+00	4
RXDR-ALERT-14ED39AC	investigating	l2-analyst-01	2026-06-30 11:45:24.590512+00	5
RXDR-ALERT-90C20A8C	resolved	l1-analyst-01	2026-06-29 04:54:32.8762+00	10
RXDR-ALERT-1BE1948A	resolved	l2-analyst-01	2026-06-30 07:45:22.446452+00	2
RXDR-ALERT-27BE618D	resolved	l1-analyst-01	2026-06-29 04:55:19.362901+00	5
RXDR-ALERT-4E290270	resolved	l2-analyst-01	2026-06-30 07:48:05.383322+00	2
RXDR-ALERT-DFFC7C47	resolved	l2-analyst-01	2026-06-30 08:30:20.875168+00	2
RXDR-ALERT-03E12F36	resolved	l2-analyst-01	2026-06-30 08:36:40.164042+00	2
RXDR-ALERT-2C6F9E74	resolved	l2-analyst-01	2026-06-29 11:35:55.978224+00	11
RXDR-ALERT-F7EA3EED	escalated	l2-analyst-01	2026-06-29 11:37:58.266858+00	2
RXDR-ALERT-F47A0025	resolved	l2-analyst-01	2026-06-30 09:33:37.955738+00	3
RXDR-ALERT-E1AD328D	resolved	l2-analyst-01	2026-06-30 09:39:14.623377+00	2
\.


--
-- Data for Name: analysts; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.analysts (analyst_id, name, role, active, created_at) FROM stdin;
l1-analyst-01	L1 Analyst 01	L1	t	2026-06-20 19:06:39.977094+00
l2-analyst-01	L2 Analyst 01	L2	t	2026-06-20 19:06:39.977094+00
soc-lead-01	SOC Lead 01	SOC_LEAD	t	2026-06-20 19:06:39.977094+00
\.


--
-- Data for Name: case_alerts; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.case_alerts (case_id, alert_id, linked_at) FROM stdin;
CASE-67f09f7b25d13efc	RXDR-ALERT-3D59C194	2026-06-21 04:30:12.284137+00
CASE-4247daea5f574f56	RXDR-ALERT-90C20A8C	2026-06-22 11:14:48.600649+00
CASE-44944bbe77c9a47f	RXDR-ALERT-DD16171A	2026-06-22 11:25:56.95464+00
CASE-0909f28a4a639bab	RXDR-ALERT-AA963AAA	2026-06-23 06:41:37.60437+00
CASE-f1d59b4a5c1e059b	RXDR-ALERT-BF761B85	2026-06-23 07:54:08.995901+00
CASE-ebbf084629a7f104	RXDR-ALERT-8D007DB8	2026-06-23 09:34:21.81868+00
CASE-98faf84debed63f4	RXDR-ALERT-413E96DC	2026-06-23 17:24:41.977917+00
CASE-bbf115bd66a24150	RXDR-ALERT-E9BCD8A7	2026-06-27 16:39:55.663723+00
CASE-e3b9092865d084ee	RXDR-ALERT-2EE1EDE8	2026-06-27 17:11:14.505861+00
CASE-4116adab30eacb18	RXDR-ALERT-2A3CE315	2026-06-27 18:15:38.761368+00
CASE-1ca901663c754e5c	RXDR-ALERT-78562448	2026-06-29 11:40:00.282011+00
CASE-af63d08ff99d85c1	RXDR-ALERT-3FC662C4	2026-06-30 05:32:35.919059+00
CASE-1a668b3f590a4c43	RXDR-ALERT-33E91FE6	2026-06-30 06:19:12.227778+00
CASE-f1d78ceae7be3440	RXDR-ALERT-78562448	2026-06-30 07:11:25.45485+00
CASE-f14d0714f5832ec9	RXDR-ALERT-2651F85B	2026-06-30 10:37:15.428655+00
CASE-d4f6eb7db5038c0b	RXDR-ALERT-3D985D69	2026-06-30 10:54:57.918457+00
\.


--
-- Data for Name: case_evidence; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.case_evidence (evidence_id, case_id, evidence_type, title, description, source_uri, sha256, collected_by, collected_at) FROM stdin;
EVD-a37095e3ee5111fc	CASE-67f09f7b25d13efc	log	Authentication log extract	Evidence metadata for brute force investigation.	opensearch://sec-events-000001/rxdr-l1-valid-0001	7f6f3c8f3df9d2b18a2a2b78dc3b4a3c6f0cf1d454ce8f79f70dcaad0f778abc	l2-analyst-01	2026-06-21 04:30:12.770647+00
EVD-1299bc8a2302c88e	CASE-67f09f7b25d13efc	dashboard_validation	phase12-core-dashboard-validation-20260623T050538Z validation evidence	Evidence metadata created by Phase 12 dashboard validation	dashboard://phase12-core-dashboard-validation-20260623T050538Z		l2-analyst-01	2026-06-23 05:05:39.513705+00
EVD-74e65548cefe3f03	CASE-0909f28a4a639bab	dashboard_note	true positive test	this is urgent	dashboard://case/CASE-0909f28a4a639bab		l2-analyst-01	2026-06-23 06:42:09.812809+00
EVD-0cec397ea51a5a64	CASE-f1d59b4a5c1e059b	dashboard_validation	Flight 1 guided SOC evidence	Evidence attached from guided frontend workflow for RXDR-ALERT-BF761B85			l2-analyst-01	2026-06-23 07:54:09.078121+00
EVD-d7327ea571004c63	CASE-ebbf084629a7f104	dashboard_note	Dashboard evidence metadata	Evidence metadata added from dashboard	dashboard://case/CASE-ebbf084629a7f104		l2-analyst-01	2026-06-23 09:36:23.695348+00
EVD-0a4636bcb20bbe3c	CASE-ebbf084629a7f104	dashboard_note	test	testing	dashboard://case/CASE-ebbf084629a7f104		l2-analyst-01	2026-06-23 09:38:10.353043+00
EVD-f4052ab4bec65a44	CASE-98faf84debed63f4	dashboard_note	false positive	testing 123	dashboard://case/CASE-98faf84debed63f4		l2-analyst-01	2026-06-27 07:46:48.559258+00
EVD-8dae00c922855f07	CASE-af63d08ff99d85c1	dashboard_note	critical	high critical event is there	dashboard://case/CASE-af63d08ff99d85c1		l2-analyst-01	2026-06-30 05:33:35.476764+00
EVD-4992b4c3fca69ffa	CASE-1a668b3f590a4c43	regression_note	Safe regression evidence	Safe regression evidence metadata	regression://20260630T061902Z/CASE-1a668b3f590a4c43		l2-analyst-01	2026-06-30 06:19:12.372768+00
EVD-6dc3461086c48885	CASE-f1d78ceae7be3440	regression_note	Full regression evidence	Full regression evidence metadata	regression://20260630T071115Z/CASE-f1d78ceae7be3440		l2-analyst-01	2026-06-30 07:11:25.613871+00
\.


--
-- Data for Name: case_evidence_registry; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.case_evidence_registry (evidence_id, case_id, alert_id, evidence_type, title, description, created_by, created_at) FROM stdin;
EVD-d5b8334add0a4ebe	CASE-edebf464786b49f1	RXDR-ALERT-40713796	auto_baseline_backfill	Backfilled baseline alert evidence	Backfilled baseline evidence for linked alert RXDR-ALERT-40713796.	system-backfill	2026-06-26 12:17:31.935582+00
EVD-aed3ac0ad3204999	CASE-98faf84debed63f4	RXDR-ALERT-413E96DC	auto_baseline_backfill	Backfilled baseline alert evidence	Backfilled baseline evidence for linked alert RXDR-ALERT-413E96DC.	system-backfill	2026-06-26 12:17:33.196757+00
EVD-93229af2d2e14ff9	CASE-ebbf084629a7f104	RXDR-ALERT-8D007DB8	auto_baseline_backfill	Backfilled baseline alert evidence	Backfilled baseline evidence for linked alert RXDR-ALERT-8D007DB8.	system-backfill	2026-06-26 12:17:34.222877+00
EVD-3f1684d74a41490c	CASE-f1d59b4a5c1e059b	RXDR-ALERT-BF761B85	auto_baseline_backfill	Backfilled baseline alert evidence	Backfilled baseline evidence for linked alert RXDR-ALERT-BF761B85.	system-backfill	2026-06-26 12:17:35.342976+00
EVD-849bef0b5a6a4559	CASE-0909f28a4a639bab	RXDR-ALERT-AA963AAA	auto_baseline_backfill	Backfilled baseline alert evidence	Backfilled baseline evidence for linked alert RXDR-ALERT-AA963AAA.	system-backfill	2026-06-26 12:17:36.095998+00
EVD-3091a511bd2847a1	CASE-44944bbe77c9a47f	RXDR-ALERT-DD16171A	auto_baseline_backfill	Backfilled baseline alert evidence	Backfilled baseline evidence for linked alert RXDR-ALERT-DD16171A.	system-backfill	2026-06-26 12:17:36.825839+00
EVD-5fcee40b1d234c9d	CASE-4247daea5f574f56	RXDR-ALERT-90C20A8C	auto_baseline_backfill	Backfilled baseline alert evidence	Backfilled baseline evidence for linked alert RXDR-ALERT-90C20A8C.	system-backfill	2026-06-26 12:17:37.60483+00
EVD-915f7fc267de49f5	CASE-67f09f7b25d13efc	RXDR-ALERT-3D59C194	auto_baseline_backfill	Backfilled baseline alert evidence	Backfilled baseline evidence for linked alert RXDR-ALERT-3D59C194.	system-backfill	2026-06-26 12:17:38.428076+00
EVD-6a75e641c371426c	CASE-43e4148cbe6f4004	RXDR-ALERT-4AADA233	auto_baseline	Baseline alert evidence	L1 investigation completed. Submitting to SOC Lead with baseline evidence.	l1-analyst-01	2026-06-26 12:18:38.541272+00
EVD-512fb259bcea4ba4	CASE-85f61a6b262948cd	RXDR-ALERT-D0428198	auto_baseline	Baseline alert evidence	L1 investigation completed. Submitting to SOC Lead with baseline evidence.	l1-analyst-01	2026-06-27 06:30:34.758968+00
EVD-1da1cdef1bbb47a5	CASE-ebbf084629a7f104	RXDR-ALERT-8D007DB8	soc_lead_return_note	SOC Lead return note	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-27 06:47:26.813221+00
EVD-d033663a733f42a5	CASE-49b586aa67e84d1c	RXDR-ALERT-5539E49F	auto_baseline	Baseline alert evidence	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-27 13:03:46.712107+00
EVD-334f41ab34b0486a	CASE-49b586aa67e84d1c	RXDR-ALERT-5539E49F	soc_lead_return_note	SOC Lead return note	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-27 13:03:47.226687+00
EVD-a31c9e1ae85244fc	CASE-bbf115bd66a24150	RXDR-ALERT-E9BCD8A7	auto_baseline	Baseline alert evidence	this is ressolved and checked 	l2-analyst-01	2026-06-27 16:39:56.29589+00
EVD-a10fb8e9f8b940fd	CASE-e3b9092865d084ee	RXDR-ALERT-2EE1EDE8	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-27 17:51:39.267522+00
EVD-d85e6bbe0bf24363	CASE-a087cefc270fad67	RXDR-ALERT-B18DB35D	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l1-analyst-01	2026-06-27 17:59:54.563865+00
EVD-ae63e0bf58a1480d	CASE-5fc18944cc144b09	RXDR-ALERT-2A3CE315	auto_baseline	Baseline alert evidence	so easy ressolved 	l1-analyst-01	2026-06-27 18:02:51.313724+00
EVD-993fa1e7bbfe4f42	CASE-a4d1470545504046	RXDR-ALERT-1131FDCF	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l1-analyst-01	2026-06-27 18:35:59.326866+00
EVD-93271b0150274d57	CASE-ea6fe164117f4504	RXDR-ALERT-2FC9089C	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l1-analyst-01	2026-06-27 18:54:13.64673+00
EVD-d212f50c10654fa0	CASE-0c81e87053e14563	RXDR-ALERT-6E0909F1	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l1-analyst-01	2026-06-28 03:15:59.034807+00
EVD-b8531cd5fb084b3a	CASE-6abec29366f543fc	RXDR-ALERT-CF49F6A0	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-28 03:19:30.725363+00
EVD-400b397890404566	CASE-709c6ce3a897430e	RXDR-ALERT-2C6F9E74	auto_baseline	Baseline alert evidence	it is ressolved 	l1-analyst-01	2026-06-28 04:24:00.63501+00
EVD-ab948a50bebf4fa6	CASE-4d0788b844a841d2	RXDR-ALERT-BDA5CBAD	auto_baseline	Baseline alert evidence	it is ressolved by l2	l2-analyst-01	2026-06-28 04:33:46.337184+00
EVD-821c1da875324e9b	CASE-66db3b649c014e7b	RXDR-ALERT-8447B355	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l1-analyst-01	2026-06-28 09:26:01.311714+00
EVD-f75e3e948c714eaa	CASE-9338369e21c8b49f	RXDR-ALERT-3488BDF6	auto_baseline	Baseline alert evidence	submit_false_positive submitted to SOC Lead.	l1-analyst-01	2026-06-28 10:30:06.299575+00
EVD-c1c6ad3318c7430b	CASE-06d28924c8604d81	RXDR-ALERT-BF7584F1	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-28 17:49:24.090672+00
EVD-296cc8ca7de845a0	CASE-481c81c4d058482a	RXDR-ALERT-27BE618D	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-29 04:55:11.74897+00
EVD-773f648f72874ad7	CASE-bed03182dedb4874	RXDR-ALERT-49328BAD	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l1-analyst-01	2026-06-29 04:56:20.448614+00
EVD-2301761bd4674916	CASE-9338369e21c8b49f	RXDR-ALERT-3488BDF6	soc_lead_return_note	SOC Lead return note	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-29 05:00:04.319653+00
EVD-59b52ad58bfe4ef3	CASE-8b6ce515e94e432f	RXDR-ALERT-8C096827	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l1-analyst-01	2026-06-29 05:01:28.575585+00
EVD-36134c462beb4443	CASE-06d28924c8604d81	RXDR-ALERT-BF7584F1	soc_lead_return_note	SOC Lead return note	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-29 07:27:49.200129+00
EVD-a427fd7bb7f44223	CASE-4d0788b844a841d2	RXDR-ALERT-BDA5CBAD	soc_lead_return_note	SOC Lead return note	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-29 07:28:28.295413+00
EVD-375b69362ecc439e	CASE-4d0788b844a841d2	RXDR-ALERT-BDA5CBAD	soc_lead_return_note	SOC Lead return note	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-29 07:28:53.697882+00
EVD-6a39c9f9c4f54101	CASE-4d0788b844a841d2	RXDR-ALERT-BDA5CBAD	soc_lead_return_note	SOC Lead return note	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-29 07:29:04.286307+00
EVD-41187986c271426f	CASE-8b6ce515e94e432f	RXDR-ALERT-8C096827	soc_lead_return_note	SOC Lead return note	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-29 07:29:23.526327+00
EVD-6b11037e1e77472d	CASE-bed03182dedb4874	RXDR-ALERT-49328BAD	soc_lead_return_note	SOC Lead return note	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-29 07:29:35.173051+00
EVD-14d1374fbe144a8d	CASE-8152bce13dd1d5da	RXDR-ALERT-2C6F9E74	auto_baseline	Baseline alert evidence	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-29 07:29:40.299814+00
EVD-1ba2c14a01c14c61	CASE-8152bce13dd1d5da	RXDR-ALERT-2C6F9E74	soc_lead_return_note	SOC Lead return note	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-29 07:29:40.825728+00
EVD-a1971099dfd14cc3	CASE-8152bce13dd1d5da	RXDR-ALERT-2C6F9E74	soc_lead_return_note	SOC Lead return note	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-29 07:35:16.277287+00
EVD-bad34e3ede88483c	CASE-8152bce13dd1d5da	RXDR-ALERT-2C6F9E74	soc_lead_return_note	SOC Lead return note	Returned by SOC Lead for more investigation.	soc-lead-01	2026-06-29 07:35:32.775237+00
EVD-fe7c14dc7e214650	CASE-ae8b6b1f254d4596	RXDR-ALERT-33E91FE6	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-29 11:31:16.310156+00
EVD-a10852b5dfa94311	CASE-b0422e82f7004b13	RXDR-ALERT-F7EA3EED	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l1-analyst-01	2026-06-29 11:37:01.047017+00
EVD-a7fd4ab839d440ba	CASE-1ca901663c754e5c	RXDR-ALERT-78562448	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-29 11:40:00.910437+00
EVD-12f1e6a5bde84533	CASE-f7b733acf03f4878	RXDR-ALERT-1C07BA23	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-29 12:18:53.874511+00
EVD-f5afed6ed0a447ea	CASE-2a37d22752c745dd	RXDR-ALERT-A84354E1	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l1-analyst-01	2026-06-29 12:19:43.254317+00
EVD-a970430c1de44bdd	CASE-248d5f3e462f465e	RXDR-ALERT-A46B8554	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-29 18:00:00.840504+00
EVD-8b86dfd0e795433b	CASE-6ab58c91f8024215	RXDR-ALERT-14ED39AC	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-29 18:09:06.135982+00
EVD-aba9fb5889644071	CASE-4e8e5890ebd14adc	RXDR-ALERT-739781E5	auto_baseline	Baseline alert evidence	API trace: L2 submit for SOC Lead review	l2-analyst-01	2026-06-29 18:11:34.55283+00
EVD-4af6e388473e414c	CASE-82aeddaece4a4401	RXDR-ALERT-4BBA1D82	auto_baseline	Baseline alert evidence	it is ressolved by sanalyst 1 testing	l1-analyst-01	2026-06-30 04:44:29.354299+00
EVD-ad8a682d2c754cbe	CASE-55ddb3c0986d44ca	RXDR-ALERT-CAC5C89A	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l1-analyst-01	2026-06-30 04:45:46.334157+00
EVD-a5bc655eeb984630	CASE-ff8a2f4c7cbb450d	RXDR-ALERT-6FDCFCBA	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l1-analyst-01	2026-06-30 04:46:16.894263+00
EVD-f69c3fab7bc14e9b	CASE-bded2df93ac842e0	RXDR-ALERT-D7205A0F	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-30 07:38:51.129703+00
EVD-7a53a00c5bb347c2	CASE-b340ee05ba314e62	RXDR-ALERT-C1881745	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-30 07:39:51.94947+00
EVD-4bbab677f925408b	CASE-752f3f2660204ebf	RXDR-ALERT-EEA54797	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-30 07:42:23.995646+00
EVD-e7e881298af14ae3	CASE-2763a82f1e8c4039	RXDR-ALERT-1BE1948A	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-30 07:45:23.478608+00
EVD-aaf1d82961974685	CASE-71bcdca38d3241bf	RXDR-ALERT-4E290270	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-30 07:48:06.410959+00
EVD-9524f82568254fd5	CASE-835d1556dcd74173	RXDR-ALERT-DFFC7C47	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-30 08:30:21.975952+00
EVD-8df186f086e34eaa	CASE-871826f1d7a74491	RXDR-ALERT-03E12F36	auto_baseline	Baseline alert evidence	submit_false_positive submitted to SOC Lead.	l2-analyst-01	2026-06-30 08:36:41.365553+00
EVD-5f4e3e5449f543d7	CASE-2177f1aa09c74efa	RXDR-ALERT-F47A0025	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-30 09:33:39.241678+00
EVD-96824d12bacc4499	CASE-3b4c2366a6fe43f8	RXDR-ALERT-E1AD328D	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l2-analyst-01	2026-06-30 09:39:15.667228+00
EVD-cf5c4cb913db4cf6	CASE-dcd156dcb1024f08	RXDR-ALERT-AAE3539E	auto_baseline	Baseline alert evidence	submit_resolved submitted to SOC Lead.	l1-analyst-01	2026-06-30 09:40:51.337496+00
\.


--
-- Data for Name: case_workflow_state; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.case_workflow_state (case_id, status, assigned_to, severity, created_at, updated_at, title, priority, source_alert_id, version, explicit_case, case_status, requested_by, owner_role) FROM stdin;
CASE-4e8e5890ebd14adc	closed	l2-analyst-01	high	2026-06-29 18:11:33.783681+00	2026-06-30 04:20:57.113206+00	Investigation for RXDR-ALERT-739781E5	P2	RXDR-ALERT-739781E5	5	f	\N	\N	\N
CASE-ff8a2f4c7cbb450d	closed_approved	l1-analyst-01	high	2026-06-30 04:46:15.983982+00	2026-06-30 07:26:08.423205+00	Investigation for RXDR-ALERT-6FDCFCBA	P2	RXDR-ALERT-6FDCFCBA	2	f	\N	\N	\N
CASE-edebf464786b49f1	closed_approved	l1-analyst-01	high	2026-06-26 12:13:14.347812+00	2026-06-26 12:13:17.273361+00	Investigation for RXDR-ALERT-40713796	P2	RXDR-ALERT-40713796	1	f	\N	\N	\N
CASE-bed03182dedb4874	returned_to_investigation	l1-analyst-01	high	2026-06-29 04:56:19.681139+00	2026-06-29 07:29:33.995198+00	Investigation for RXDR-ALERT-49328BAD	P2	RXDR-ALERT-49328BAD	1	f	\N	\N	\N
CASE-ae8b6b1f254d4596	returned_to_investigation	l2-analyst-01	high	2026-06-29 11:31:15.53828+00	2026-06-30 06:19:10.428181+00	Investigation for RXDR-ALERT-33E91FE6	P2	RXDR-ALERT-33E91FE6	4	f	\N	\N	\N
CASE-44944bbe77c9a47f	open	soc-lead-01	high	2026-06-22 11:25:56.95464+00	2026-06-22 11:25:56.95464+00	SOC Alert Case	low	RXDR-ALERT-DD16171A	1	t	open	soc-lead-01	soc_l1
CASE-4d0788b844a841d2	returned_to_investigation	l2-analyst-01	high	2026-06-28 04:33:45.579833+00	2026-06-29 07:29:03.242097+00	Investigation for RXDR-ALERT-BDA5CBAD	P2	RXDR-ALERT-BDA5CBAD	1	f	\N	\N	\N
CASE-82aeddaece4a4401	pending_lead_review	l1-analyst-01	high	2026-06-30 04:44:28.567591+00	2026-06-30 04:44:28.567591+00	Investigation for RXDR-ALERT-4BBA1D82	P2	RXDR-ALERT-4BBA1D82	1	f	\N	\N	\N
CASE-481c81c4d058482a	reopened_pending_assignment	soc-lead-01	high	2026-06-29 04:55:10.914657+00	2026-06-29 09:11:24.838738+00	Investigation for RXDR-ALERT-27BE618D	P2	RXDR-ALERT-27BE618D	2	f	\N	\N	\N
CASE-43e4148cbe6f4004	open	l1-analyst-01	high	2026-06-26 12:18:37.680629+00	2026-06-27 06:34:10.47765+00	Investigation for RXDR-ALERT-4AADA233	P2	RXDR-ALERT-4AADA233	2	f	\N	\N	\N
CASE-709c6ce3a897430e	closed_approved	l1-analyst-01	high	2026-06-28 04:23:59.841031+00	2026-06-29 11:36:18.507452+00	Investigation for RXDR-ALERT-2C6F9E74	P2	RXDR-ALERT-2C6F9E74	4	f	\N	\N	\N
CASE-5fc18944cc144b09	closed_approved	l1-analyst-01	high	2026-06-27 18:02:50.51584+00	2026-06-27 18:14:18.685384+00	Investigation for RXDR-ALERT-2A3CE315	P2	RXDR-ALERT-2A3CE315	1	f	\N	\N	\N
CASE-6ab58c91f8024215	returned_to_investigation	l1-analyst-01	high	2026-06-29 18:09:05.377957+00	2026-06-29 18:09:11.941119+00	Investigation for RXDR-ALERT-14ED39AC	P2	RXDR-ALERT-14ED39AC	2	f	\N	\N	\N
CASE-aaefefe0f099c64a	open	l1-analyst-01	high	2026-06-27 16:42:26.276717+00	2026-06-27 16:42:26.276717+00	Investigation for RXDR-ALERT-935C7F39	high	RXDR-ALERT-935C7F39	1	f	\N	\N	\N
CASE-55ddb3c0986d44ca	pending_lead_review	l1-analyst-01	high	2026-06-30 04:45:45.575038+00	2026-06-30 04:45:45.575038+00	Investigation for RXDR-ALERT-CAC5C89A	P2	RXDR-ALERT-CAC5C89A	1	f	\N	\N	\N
CASE-06d28924c8604d81	closed_approved	l1-analyst-01	high	2026-06-28 17:49:23.332687+00	2026-06-30 07:38:29.215947+00	Investigation for RXDR-ALERT-BF7584F1	P2	RXDR-ALERT-BF7584F1	5	f	\N	\N	\N
CASE-752f3f2660204ebf	closed_approved	l2-analyst-01	high	2026-06-30 07:42:23.223214+00	2026-06-30 07:43:02.297852+00	Investigation for RXDR-ALERT-EEA54797	P2	RXDR-ALERT-EEA54797	3	f	\N	\N	\N
CASE-3b4c2366a6fe43f8	pending_lead_review	l2-analyst-01	high	2026-06-30 09:39:14.885379+00	2026-06-30 09:39:14.885379+00	Investigation for RXDR-ALERT-E1AD328D	P2	RXDR-ALERT-E1AD328D	1	f	\N	\N	\N
CASE-2177f1aa09c74efa	closed_approved	l2-analyst-01	high	2026-06-30 09:33:38.273095+00	2026-06-30 09:34:05.218015+00	Investigation for RXDR-ALERT-F47A0025	P2	RXDR-ALERT-F47A0025	2	f	\N	\N	\N
CASE-2763a82f1e8c4039	closed_approved	l2-analyst-01	high	2026-06-30 07:45:22.708531+00	2026-06-30 07:45:34.034198+00	Investigation for RXDR-ALERT-1BE1948A	P2	RXDR-ALERT-1BE1948A	2	f	\N	\N	\N
CASE-dcd156dcb1024f08	pending_lead_review	l1-analyst-01	high	2026-06-30 09:40:50.557694+00	2026-06-30 09:40:50.557694+00	Investigation for RXDR-ALERT-AAE3539E	P2	RXDR-ALERT-AAE3539E	1	f	\N	\N	\N
CASE-bded2df93ac842e0	closed_approved	l2-analyst-01	high	2026-06-30 07:38:50.358435+00	2026-06-30 07:39:04.136823+00	Investigation for RXDR-ALERT-D7205A0F	P2	RXDR-ALERT-D7205A0F	2	f	\N	\N	\N
CASE-71bcdca38d3241bf	closed_approved	l2-analyst-01	high	2026-06-30 07:48:05.641236+00	2026-06-30 07:49:27.932479+00	Investigation for RXDR-ALERT-4E290270	P2	RXDR-ALERT-4E290270	2	f	\N	\N	\N
CASE-b340ee05ba314e62	closed_approved	l2-analyst-01	high	2026-06-30 07:39:51.110217+00	2026-06-30 07:40:00.307061+00	Investigation for RXDR-ALERT-C1881745	P2	RXDR-ALERT-C1881745	2	f	\N	\N	\N
CASE-871826f1d7a74491	closed_false_positive	l2-analyst-01	high	2026-06-30 08:36:40.494188+00	2026-06-30 08:36:47.134708+00	Investigation for RXDR-ALERT-03E12F36	P2	RXDR-ALERT-03E12F36	2	f	\N	\N	\N
CASE-bbf115bd66a24150	open	l2-analyst-01	high	2026-06-27 16:39:55.532275+00	2026-06-27 17:00:23.549129+00	SOC Alert Case	P2	RXDR-ALERT-E9BCD8A7	3	t	open	l2-analyst-01	soc_l2
CASE-4247daea5f574f56	closed_approved	l1-analyst-01	high	2026-06-22 11:14:48.600649+00	2026-06-29 04:54:33.185776+00	SOC Alert Case	high	RXDR-ALERT-90C20A8C	14	t	closed	l1-analyst-01	soc_l1
CASE-835d1556dcd74173	closed_approved	l2-analyst-01	high	2026-06-30 08:30:21.187414+00	2026-06-30 08:30:44.020071+00	Investigation for RXDR-ALERT-DFFC7C47	P2	RXDR-ALERT-DFFC7C47	2	f	\N	\N	\N
CASE-67f09f7b25d13efc	open	l2-analyst-01	high	2026-06-21 04:30:12.284137+00	2026-06-23 06:43:16.959708+00	SOC Alert Case	high	RXDR-ALERT-3D59C194	5	t	open	l2-analyst-01	soc_l2
CASE-0909f28a4a639bab	open	l1-analyst-01	high	2026-06-23 06:41:37.60437+00	2026-06-23 06:44:01.246432+00	SOC Alert Case	high	RXDR-ALERT-AA963AAA	2	t	open	l1-analyst-01	soc_l1
CASE-f1d59b4a5c1e059b	open	l1-analyst-01	high	2026-06-23 07:54:08.995901+00	2026-06-23 07:54:08.995901+00	SOC Alert Case	high	RXDR-ALERT-BF761B85	1	t	open	l1-analyst-01	soc_l1
CASE-d9dd7ba8972040a8	returned_to_investigation	l1-analyst-01	\N	2026-06-29 09:27:26.530831+00	2026-06-29 09:35:51.088047+00	SOC Alert Case	\N	RXDR-ALERT-NOTREAL	2	t	open	l1-analyst-01	soc_l1
CASE-64e4d72283554d85	returned_to_investigation	l1-analyst-01	\N	2026-06-29 11:30:56.363629+00	2026-06-29 11:30:56.363629+00	SOC Alert Case	\N	RXDR-ALERT-64EAC96E	1	t	open	l1-analyst-01	soc_l1
CASE-4116adab30eacb18	closed_approved	l1-analyst-01	high	2026-06-27 18:15:38.761368+00	2026-06-27 18:15:38.761368+00	SOC Alert Case	high	RXDR-ALERT-2A3CE315	1	t	open	l1-analyst-01	soc_l1
CASE-2a37d22752c745dd	returned_to_investigation	l1-analyst-01	high	2026-06-29 12:19:42.469443+00	2026-06-29 12:19:49.102826+00	Investigation for RXDR-ALERT-A84354E1	P2	RXDR-ALERT-A84354E1	2	f	\N	\N	\N
CASE-0c81e87053e14563	returned_to_investigation	l1-analyst-01	high	2026-06-28 03:15:58.174485+00	2026-06-29 08:09:36.916848+00	Investigation for RXDR-ALERT-6E0909F1	P2	RXDR-ALERT-6E0909F1	2	f	\N	\N	\N
CASE-b0422e82f7004b13	returned_to_investigation	l1-analyst-01	high	2026-06-29 11:37:00.283839+00	2026-06-29 11:37:06.091411+00	Investigation for RXDR-ALERT-F7EA3EED	P2	RXDR-ALERT-F7EA3EED	2	f	\N	\N	\N
CASE-49b586aa67e84d1c	returned_to_investigation	l1-analyst-01	high	2026-06-27 13:03:45.964965+00	2026-06-29 07:56:53.912795+00	Investigation for RXDR-ALERT-5539E49F	P2	RXDR-ALERT-5539E49F	2	f	\N	\N	\N
CASE-9338369e21c8b49f	pending_lead_review	l1-analyst-01	high	2026-06-28 07:20:49.935109+00	2026-06-29 17:58:47.914974+00	Investigation for RXDR-ALERT-3488BDF6	high	RXDR-ALERT-3488BDF6	1	f	\N	\N	\N
CASE-248d5f3e462f465e	returned_to_investigation	l1-analyst-01	high	2026-06-29 18:00:00.074672+00	2026-06-29 18:00:13.86495+00	Investigation for RXDR-ALERT-A46B8554	P2	RXDR-ALERT-A46B8554	2	f	\N	\N	\N
CASE-8152bce13dd1d5da	closed_approved	l1-analyst-01	high	2026-06-28 04:24:58.481374+00	2026-06-29 11:36:18.507452+00	Investigation for RXDR-ALERT-2C6F9E74	high	RXDR-ALERT-2C6F9E74	4	f	\N	\N	\N
CASE-85f61a6b262948cd	investigating	l1-analyst-01	high	2026-06-27 06:30:33.932335+00	2026-06-27 07:44:13.203046+00	Investigation for RXDR-ALERT-D0428198	P2	RXDR-ALERT-D0428198	3	f	\N	\N	\N
CASE-f7b733acf03f4878	returned_to_investigation	l1-analyst-01	high	2026-06-29 12:18:53.117747+00	2026-06-29 18:00:57.814945+00	Investigation for RXDR-ALERT-1C07BA23	P2	RXDR-ALERT-1C07BA23	5	f	\N	\N	\N
CASE-a087cefc270fad67	returned_to_investigation	l1-analyst-01	high	2026-06-27 17:03:54.230975+00	2026-06-29 11:30:14.713047+00	Investigation for RXDR-ALERT-B18DB35D	high	RXDR-ALERT-B18DB35D	3	f	\N	\N	\N
CASE-66db3b649c014e7b	closed_approved	l1-analyst-01	high	2026-06-28 09:26:00.551439+00	2026-06-28 17:36:52.456184+00	Investigation for RXDR-ALERT-8447B355	P2	RXDR-ALERT-8447B355	1	f	\N	\N	\N
CASE-a4d1470545504046	returned_to_investigation	l1-analyst-01	high	2026-06-27 18:35:58.547752+00	2026-06-29 09:26:13.503405+00	Investigation for RXDR-ALERT-1131FDCF	P2	RXDR-ALERT-1131FDCF	4	f	\N	\N	\N
CASE-6abec29366f543fc	reopened_pending_assignment	soc-lead-01	high	2026-06-28 03:19:29.948936+00	2026-06-29 09:11:39.718622+00	Investigation for RXDR-ALERT-CF49F6A0	P2	RXDR-ALERT-CF49F6A0	2	f	\N	\N	\N
CASE-ea6fe164117f4504	returned_to_investigation	l1-analyst-01	high	2026-06-27 18:54:12.884195+00	2026-06-29 08:11:50.521939+00	Investigation for RXDR-ALERT-2FC9089C	P2	RXDR-ALERT-2FC9089C	2	f	\N	\N	\N
CASE-8b6ce515e94e432f	returned_to_investigation	l1-analyst-01	high	2026-06-29 05:01:27.82138+00	2026-06-29 07:29:22.38676+00	Investigation for RXDR-ALERT-8C096827	P2	RXDR-ALERT-8C096827	1	f	\N	\N	\N
CASE-1d4b5653e508d2e8	closed_approved	l2-analyst-01	medium	2026-06-30 09:50:33.084549+00	2026-06-30 09:50:43.001515+00	Investigation for RXDR-ALERT-87E92C5B	medium	RXDR-ALERT-87E92C5B	2	f	\N	\N	\N
CASE-98faf84debed63f4	open	soc-lead-01	high	2026-06-23 17:24:41.977917+00	2026-06-27 07:46:29.233893+00	SOC Alert Case	high	RXDR-ALERT-413E96DC	5	t	open	soc-lead-01	soc_l1
CASE-ebbf084629a7f104	returned_to_investigation	l1-analyst-01	high	2026-06-23 09:34:21.81868+00	2026-06-29 07:56:53.912795+00	SOC Alert Case	high	RXDR-ALERT-8D007DB8	7	t	open	l1-analyst-01	soc_l1
CASE-e3b9092865d084ee	reopened_pending_assignment	soc-lead-01	high	2026-06-27 17:11:14.505861+00	2026-06-29 09:11:44.143513+00	SOC Alert Case	high	RXDR-ALERT-2EE1EDE8	2	t	open	soc-lead-01	soc_l1
CASE-f1d78ceae7be3440	open	l1-analyst-01	high	2026-06-30 07:11:25.45485+00	2026-06-30 10:41:03.484327+00	SOC Alert Case	high	RXDR-ALERT-78562448	3	t	open	l1-analyst-01	soc_l1
CASE-f14d0714f5832ec9	open	l1-analyst-01	medium	2026-06-30 09:58:08.55455+00	2026-06-30 10:40:22.856247+00	SOC Alert Case	medium	RXDR-ALERT-2651F85B	5	t	open	l1-analyst-01	soc_l1
CASE-d4f6eb7db5038c0b	open	l1-analyst-01	high	2026-06-30 10:00:36.525014+00	2026-06-30 10:54:57.918457+00	SOC Alert Case	high	RXDR-ALERT-3D985D69	3	t	open	l1-analyst-01	soc_l1
CASE-1a668b3f590a4c43	returned_to_investigation	l1-analyst-01	high	2026-06-30 06:19:12.227778+00	2026-06-30 06:19:12.227778+00	SOC Alert Case	high	RXDR-ALERT-33E91FE6	1	t	open	l1-analyst-01	soc_l1
CASE-1ca901663c754e5c	returned_to_investigation	l2-analyst-01	high	2026-06-29 11:40:00.144822+00	2026-06-30 17:56:26.360607+00	SOC Alert Case	P2	RXDR-ALERT-78562448	5	t	closed	l2-analyst-01	soc_l2
CASE-af63d08ff99d85c1	closed_approved	l1-analyst-01	high	2026-06-30 05:32:35.919059+00	2026-06-30 18:03:27.189602+00	SOC Alert Case	high	RXDR-ALERT-3FC662C4	3	t	open	l1-analyst-01	soc_l1
\.


--
-- Data for Name: compliance_evaluations; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.compliance_evaluations (evaluation_id, framework, scope, status, score, passed_controls, partial_controls, failed_controls, results, created_by, created_at) FROM stdin;
CMP-898ce5b9fdaf14d9	Raqeeb baseline	phase08-compliance-lifecycle	ready	100	5	0	0	[{"control_id": "RXDR-COMP-001", "description": "Validates that workflow, case, evidence, approval, and response actions produce audit evidence.", "domain": "auditability", "evidence": {"opensearch_counts": {"sec-audit-000001": 10}}, "evidence_sources": ["sec-audit-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Audit Trail Integrity", "status": "passed", "summary": "Audit index contains Phase 6 and Phase 7 workflow, case, evidence, and response events."}, {"control_id": "RXDR-COMP-002", "description": "Validates that investigations preserve linked alerts, evidence metadata, and analyst notes.", "domain": "incident_evidence", "evidence": {"opensearch_counts": {"sec-evidence-000001": 1}, "postgres_counts": {"case_evidence": 1, "case_workflow_state": 1, "workflow_notes": 2}}, "evidence_sources": ["case_workflow_state", "case_evidence", "sec-evidence-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Case and Evidence Preservation", "status": "passed", "summary": "Case and evidence records are available in PostgreSQL and OpenSearch."}, {"control_id": "RXDR-COMP-003", "description": "Validates that simulated response actions require approval and governance records.", "domain": "response_governance", "evidence": {"opensearch_counts": {"sec-actions-000001": 1, "sec-approvals-000001": 1, "sec-governance-000001": 3}, "postgres_counts": {"response_actions": 1, "response_approvals": 1, "response_governance": 3}}, "evidence_sources": ["response_actions", "response_approvals", "response_governance"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Governed Response Approval", "status": "passed", "summary": "Governed response action, approval, and simulated execution evidence are present."}, {"control_id": "RXDR-COMP-004", "description": "Validates that compliance and lifecycle snapshots can be persisted for later reporting.", "domain": "log_lifecycle", "evidence": {"present": [".opensearch-observability", ".plugins-ml-config", "sec-actions-000001", "sec-alerts-000001", "sec-approvals-000001", "sec-audit-000001", "sec-cases-000001", "sec-compliance-000001", "sec-detections-000001", "sec-dlq-000001", "sec-events-000001", "sec-evidence-000001", "sec-governance-000001", "sec-lifecycle-000001", "sec-ml-000001", "sec-ml-feedback-000001", "sec-nlp-000001", "sec-reports-000001", "sec-risk-000001", "sec-source-health-000001", "sec-suppressed-000001", "sec-suppressions-000001", "sec-ti-matches-000001", "sec-workflow-000001", "sec-xai-000001"], "required_indices": ["sec-compliance-000001", "sec-lifecycle-000001"]}, "evidence_sources": ["sec-compliance-000001", "sec-lifecycle-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Lifecycle Evidence Readiness", "status": "passed", "summary": "Compliance and lifecycle indices are available for persistent snapshots."}, {"control_id": "RXDR-COMP-005", "description": "Validates that index inventory and lifecycle estimates are available for retention planning.", "domain": "storage_optimization", "evidence": {"index_count": 25, "total_store_bytes": 228811}, "evidence_sources": ["OpenSearch index inventory"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Storage Cost Awareness", "status": "passed", "summary": "OpenSearch index inventory is available for lifecycle and cost estimation."}]	soc-lead-01	2026-06-21 12:04:48.412998+00
CMP-f6bd737fcbb13a4b	Raqeeb baseline	phase08-final-closure	ready	100	5	0	0	[{"control_id": "RXDR-COMP-001", "description": "Validates that workflow, case, evidence, approval, and response actions produce audit evidence.", "domain": "auditability", "evidence": {"opensearch_counts": {"sec-audit-000001": 12}}, "evidence_sources": ["sec-audit-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Audit Trail Integrity", "status": "passed", "summary": "Audit index contains Phase 6 and Phase 7 workflow, case, evidence, and response events."}, {"control_id": "RXDR-COMP-002", "description": "Validates that investigations preserve linked alerts, evidence metadata, and analyst notes.", "domain": "incident_evidence", "evidence": {"opensearch_counts": {"sec-evidence-000001": 1}, "postgres_counts": {"case_evidence": 1, "case_workflow_state": 1, "workflow_notes": 2}}, "evidence_sources": ["case_workflow_state", "case_evidence", "sec-evidence-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Case and Evidence Preservation", "status": "passed", "summary": "Case and evidence records are available in PostgreSQL and OpenSearch."}, {"control_id": "RXDR-COMP-003", "description": "Validates that simulated response actions require approval and governance records.", "domain": "response_governance", "evidence": {"opensearch_counts": {"sec-actions-000001": 1, "sec-approvals-000001": 1, "sec-governance-000001": 3}, "postgres_counts": {"response_actions": 1, "response_approvals": 1, "response_governance": 3}}, "evidence_sources": ["response_actions", "response_approvals", "response_governance"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Governed Response Approval", "status": "passed", "summary": "Governed response action, approval, and simulated execution evidence are present."}, {"control_id": "RXDR-COMP-004", "description": "Validates that compliance and lifecycle snapshots can be persisted for later reporting.", "domain": "log_lifecycle", "evidence": {"present": [".opensearch-observability", ".plugins-ml-config", "sec-actions-000001", "sec-alerts-000001", "sec-approvals-000001", "sec-audit-000001", "sec-cases-000001", "sec-compliance-000001", "sec-detections-000001", "sec-dlq-000001", "sec-events-000001", "sec-evidence-000001", "sec-governance-000001", "sec-lifecycle-000001", "sec-ml-000001", "sec-ml-feedback-000001", "sec-nlp-000001", "sec-reports-000001", "sec-risk-000001", "sec-source-health-000001", "sec-suppressed-000001", "sec-suppressions-000001", "sec-ti-matches-000001", "sec-workflow-000001", "sec-xai-000001"], "required_indices": ["sec-compliance-000001", "sec-lifecycle-000001"]}, "evidence_sources": ["sec-compliance-000001", "sec-lifecycle-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Lifecycle Evidence Readiness", "status": "passed", "summary": "Compliance and lifecycle indices are available for persistent snapshots."}, {"control_id": "RXDR-COMP-005", "description": "Validates that index inventory and lifecycle estimates are available for retention planning.", "domain": "storage_optimization", "evidence": {"index_count": 25, "total_store_bytes": 247303}, "evidence_sources": ["OpenSearch index inventory"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Storage Cost Awareness", "status": "passed", "summary": "OpenSearch index inventory is available for lifecycle and cost estimation."}]	soc-lead-01	2026-06-21 13:07:43.892864+00
CMP-236de952ebe829bc	Raqeeb baseline	phase12-core-dashboard-validation-20260623T050538Z	ready	100	5	0	0	[{"control_id": "RXDR-COMP-001", "description": "Validates that workflow, case, evidence, approval, and response actions produce audit evidence.", "domain": "auditability", "evidence": {"opensearch_counts": {"sec-audit-000001": 35}}, "evidence_sources": ["sec-audit-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Audit Trail Integrity", "status": "passed", "summary": "Audit index contains Phase 6 and Phase 7 workflow, case, evidence, and response events."}, {"control_id": "RXDR-COMP-002", "description": "Validates that investigations preserve linked alerts, evidence metadata, and analyst notes.", "domain": "incident_evidence", "evidence": {"opensearch_counts": {"sec-evidence-000001": 2}, "postgres_counts": {"case_evidence": 2, "case_workflow_state": 3, "workflow_notes": 4}}, "evidence_sources": ["case_workflow_state", "case_evidence", "sec-evidence-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Case and Evidence Preservation", "status": "passed", "summary": "Case and evidence records are available in PostgreSQL and OpenSearch."}, {"control_id": "RXDR-COMP-003", "description": "Validates that simulated response actions require approval and governance records.", "domain": "response_governance", "evidence": {"opensearch_counts": {"sec-actions-000001": 2, "sec-approvals-000001": 2, "sec-governance-000001": 6}, "postgres_counts": {"response_actions": 2, "response_approvals": 2, "response_governance": 6}}, "evidence_sources": ["response_actions", "response_approvals", "response_governance"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Governed Response Approval", "status": "passed", "summary": "Governed response action, approval, and simulated execution evidence are present."}, {"control_id": "RXDR-COMP-004", "description": "Validates that compliance and lifecycle snapshots can be persisted for later reporting.", "domain": "log_lifecycle", "evidence": {"present": [".opensearch-observability", ".plugins-ml-config", "sec-actions-000001", "sec-alerts-000001", "sec-approvals-000001", "sec-audit-000001", "sec-cases-000001", "sec-compliance-000001", "sec-detections-000001", "sec-dlq-000001", "sec-events-000001", "sec-evidence-000001", "sec-governance-000001", "sec-lifecycle-000001", "sec-ml-000001", "sec-ml-feedback-000001", "sec-nlp-000001", "sec-reports-000001", "sec-risk-000001", "sec-source-health-000001", "sec-suppressed-000001", "sec-suppressions-000001", "sec-ti-matches-000001", "sec-workflow-000001", "sec-xai-000001"], "required_indices": ["sec-compliance-000001", "sec-lifecycle-000001"]}, "evidence_sources": ["sec-compliance-000001", "sec-lifecycle-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Lifecycle Evidence Readiness", "status": "passed", "summary": "Compliance and lifecycle indices are available for persistent snapshots."}, {"control_id": "RXDR-COMP-005", "description": "Validates that index inventory and lifecycle estimates are available for retention planning.", "domain": "storage_optimization", "evidence": {"index_count": 25, "total_store_bytes": 422926}, "evidence_sources": ["OpenSearch index inventory"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Storage Cost Awareness", "status": "passed", "summary": "OpenSearch index inventory is available for lifecycle and cost estimation."}]	soc-lead-01	2026-06-23 05:05:45.123875+00
CMP-d7c126d147419857	Raqeeb baseline	phase08-compliance-lifecycle	ready	100	5	0	0	[{"control_id": "RXDR-COMP-001", "description": "Validates that workflow, case, evidence, approval, and response actions produce audit evidence.", "domain": "auditability", "evidence": {"opensearch_counts": {"sec-audit-000001": 47}}, "evidence_sources": ["sec-audit-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Audit Trail Integrity", "status": "passed", "summary": "Audit index contains Phase 6 and Phase 7 workflow, case, evidence, and response events."}, {"control_id": "RXDR-COMP-002", "description": "Validates that investigations preserve linked alerts, evidence metadata, and analyst notes.", "domain": "incident_evidence", "evidence": {"opensearch_counts": {"sec-evidence-000001": 3}, "postgres_counts": {"case_evidence": 3, "case_workflow_state": 4, "workflow_notes": 5}}, "evidence_sources": ["case_workflow_state", "case_evidence", "sec-evidence-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Case and Evidence Preservation", "status": "passed", "summary": "Case and evidence records are available in PostgreSQL and OpenSearch."}, {"control_id": "RXDR-COMP-003", "description": "Validates that simulated response actions require approval and governance records.", "domain": "response_governance", "evidence": {"opensearch_counts": {"sec-actions-000001": 5, "sec-approvals-000001": 2, "sec-governance-000001": 9}, "postgres_counts": {"response_actions": 5, "response_approvals": 2, "response_governance": 9}}, "evidence_sources": ["response_actions", "response_approvals", "response_governance"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Governed Response Approval", "status": "passed", "summary": "Governed response action, approval, and simulated execution evidence are present."}, {"control_id": "RXDR-COMP-004", "description": "Validates that compliance and lifecycle snapshots can be persisted for later reporting.", "domain": "log_lifecycle", "evidence": {"present": [".opensearch-observability", ".plugins-ml-config", "sec-actions-000001", "sec-alerts-000001", "sec-approvals-000001", "sec-audit-000001", "sec-cases-000001", "sec-compliance-000001", "sec-detections-000001", "sec-dlq-000001", "sec-events-000001", "sec-evidence-000001", "sec-governance-000001", "sec-lifecycle-000001", "sec-ml-000001", "sec-ml-feedback-000001", "sec-nlp-000001", "sec-reports-000001", "sec-risk-000001", "sec-source-health-000001", "sec-suppressed-000001", "sec-suppressions-000001", "sec-ti-matches-000001", "sec-workflow-000001", "sec-xai-000001"], "required_indices": ["sec-compliance-000001", "sec-lifecycle-000001"]}, "evidence_sources": ["sec-compliance-000001", "sec-lifecycle-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Lifecycle Evidence Readiness", "status": "passed", "summary": "Compliance and lifecycle indices are available for persistent snapshots."}, {"control_id": "RXDR-COMP-005", "description": "Validates that index inventory and lifecycle estimates are available for retention planning.", "domain": "storage_optimization", "evidence": {"index_count": 25, "total_store_bytes": 657642}, "evidence_sources": ["OpenSearch index inventory"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Storage Cost Awareness", "status": "passed", "summary": "OpenSearch index inventory is available for lifecycle and cost estimation."}]	soc-lead-01	2026-06-23 06:45:17.474798+00
CMP-636ef90ad8229f2d	Raqeeb baseline	flight1-guided-frontend	ready	100	5	0	0	[{"control_id": "RXDR-COMP-001", "description": "Validates that workflow, case, evidence, approval, and response actions produce audit evidence.", "domain": "auditability", "evidence": {"opensearch_counts": {"sec-audit-000001": 59}}, "evidence_sources": ["sec-audit-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Audit Trail Integrity", "status": "passed", "summary": "Audit index contains Phase 6 and Phase 7 workflow, case, evidence, and response events."}, {"control_id": "RXDR-COMP-002", "description": "Validates that investigations preserve linked alerts, evidence metadata, and analyst notes.", "domain": "incident_evidence", "evidence": {"opensearch_counts": {"sec-evidence-000001": 4}, "postgres_counts": {"case_evidence": 4, "case_workflow_state": 5, "workflow_notes": 6}}, "evidence_sources": ["case_workflow_state", "case_evidence", "sec-evidence-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Case and Evidence Preservation", "status": "passed", "summary": "Case and evidence records are available in PostgreSQL and OpenSearch."}, {"control_id": "RXDR-COMP-003", "description": "Validates that simulated response actions require approval and governance records.", "domain": "response_governance", "evidence": {"opensearch_counts": {"sec-actions-000001": 6, "sec-approvals-000001": 3, "sec-governance-000001": 12}, "postgres_counts": {"response_actions": 6, "response_approvals": 3, "response_governance": 12}}, "evidence_sources": ["response_actions", "response_approvals", "response_governance"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Governed Response Approval", "status": "passed", "summary": "Governed response action, approval, and simulated execution evidence are present."}, {"control_id": "RXDR-COMP-004", "description": "Validates that compliance and lifecycle snapshots can be persisted for later reporting.", "domain": "log_lifecycle", "evidence": {"present": [".opensearch-observability", ".plugins-ml-config", "sec-actions-000001", "sec-alerts-000001", "sec-approvals-000001", "sec-audit-000001", "sec-cases-000001", "sec-compliance-000001", "sec-detections-000001", "sec-dlq-000001", "sec-events-000001", "sec-evidence-000001", "sec-governance-000001", "sec-lifecycle-000001", "sec-ml-000001", "sec-ml-feedback-000001", "sec-nlp-000001", "sec-reports-000001", "sec-risk-000001", "sec-source-health-000001", "sec-suppressed-000001", "sec-suppressions-000001", "sec-ti-matches-000001", "sec-workflow-000001", "sec-xai-000001"], "required_indices": ["sec-compliance-000001", "sec-lifecycle-000001"]}, "evidence_sources": ["sec-compliance-000001", "sec-lifecycle-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Lifecycle Evidence Readiness", "status": "passed", "summary": "Compliance and lifecycle indices are available for persistent snapshots."}, {"control_id": "RXDR-COMP-005", "description": "Validates that index inventory and lifecycle estimates are available for retention planning.", "domain": "storage_optimization", "evidence": {"index_count": 25, "total_store_bytes": 752637}, "evidence_sources": ["OpenSearch index inventory"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Storage Cost Awareness", "status": "passed", "summary": "OpenSearch index inventory is available for lifecycle and cost estimation."}]	soc-lead-01	2026-06-23 07:54:22.046174+00
CMP-d4a56a4982bc6911	Raqeeb baseline	phase08-compliance-lifecycle	ready	100	5	0	0	[{"control_id": "RXDR-COMP-001", "description": "Validates that workflow, case, evidence, approval, and response actions produce audit evidence.", "domain": "auditability", "evidence": {"opensearch_counts": {"sec-audit-000001": 134}}, "evidence_sources": ["sec-audit-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Audit Trail Integrity", "status": "passed", "summary": "Audit index contains Phase 6 and Phase 7 workflow, case, evidence, and response events."}, {"control_id": "RXDR-COMP-002", "description": "Validates that investigations preserve linked alerts, evidence metadata, and analyst notes.", "domain": "incident_evidence", "evidence": {"opensearch_counts": {"sec-evidence-000001": 29}, "postgres_counts": {"case_evidence": 7, "case_workflow_state": 11, "workflow_notes": 17}}, "evidence_sources": ["case_workflow_state", "case_evidence", "sec-evidence-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Case and Evidence Preservation", "status": "passed", "summary": "Case and evidence records are available in PostgreSQL and OpenSearch."}, {"control_id": "RXDR-COMP-003", "description": "Validates that simulated response actions require approval and governance records.", "domain": "response_governance", "evidence": {"opensearch_counts": {"sec-actions-000001": 21, "sec-approvals-000001": 15, "sec-governance-000001": 99}, "postgres_counts": {"response_actions": 21, "response_approvals": 15, "response_governance": 40}}, "evidence_sources": ["response_actions", "response_approvals", "response_governance"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Governed Response Approval", "status": "passed", "summary": "Governed response action, approval, and simulated execution evidence are present."}, {"control_id": "RXDR-COMP-004", "description": "Validates that compliance and lifecycle snapshots can be persisted for later reporting.", "domain": "log_lifecycle", "evidence": {"present": [".opensearch-observability", ".plugins-ml-config", "sec-actions-000001", "sec-alerts-000001", "sec-approvals-000001", "sec-audit-000001", "sec-cases-000001", "sec-compliance-000001", "sec-detections-000001", "sec-dlq-000001", "sec-events-000001", "sec-evidence-000001", "sec-governance-000001", "sec-lifecycle-000001", "sec-ml-000001", "sec-ml-feedback-000001", "sec-nlp-000001", "sec-reports-000001", "sec-risk-000001", "sec-source-health-000001", "sec-suppressed-000001", "sec-suppressions-000001", "sec-ti-matches-000001", "sec-workflow-000001", "sec-xai-000001"], "required_indices": ["sec-compliance-000001", "sec-lifecycle-000001"]}, "evidence_sources": ["sec-compliance-000001", "sec-lifecycle-000001"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Lifecycle Evidence Readiness", "status": "passed", "summary": "Compliance and lifecycle indices are available for persistent snapshots."}, {"control_id": "RXDR-COMP-005", "description": "Validates that index inventory and lifecycle estimates are available for retention planning.", "domain": "storage_optimization", "evidence": {"index_count": 25, "total_store_bytes": 798453}, "evidence_sources": ["OpenSearch index inventory"], "mapped_frameworks": ["ISO 27001", "NIST CSF", "SOC 2"], "name": "Storage Cost Awareness", "status": "passed", "summary": "OpenSearch index inventory is available for lifecycle and cost estimation."}]	soc-lead-01	2026-06-27 13:15:24.402016+00
\.


--
-- Data for Name: lifecycle_snapshots; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.lifecycle_snapshots (snapshot_id, total_indices, total_docs, total_store_bytes, hot_days, warm_days, cold_days, estimated_monthly_growth_bytes, recommendations, created_by, created_at) FROM stdin;
LFC-40d7e70d8174d51d	25	47	235864	30	180	365	7075920	{"cold_tier": {"days": 365, "purpose": "Long-term retention evidence with reduced query expectations."}, "cost_controls": ["Move verbose logs from hot to warm after active investigation period.", "Retain audit, case, evidence, response, compliance, and lifecycle indices longer than noisy telemetry.", "Use lifecycle snapshots to compare growth before expanding retention."], "hot_tier": {"days": 30, "purpose": "Recent search, dashboards, SOC triage, and active investigations."}, "warm_tier": {"days": 180, "purpose": "Lower-cost searchable evidence and compliance lookback."}}	soc-lead-01	2026-06-21 12:04:48.657294+00
LFC-154c5f47f6b32930	25	50	247303	30	180	365	7419090	{"cold_tier": {"days": 365, "purpose": "Long-term retention evidence with reduced query expectations."}, "cost_controls": ["Move verbose logs from hot to warm after active investigation period.", "Retain audit, case, evidence, response, compliance, and lifecycle indices longer than noisy telemetry.", "Use lifecycle snapshots to compare growth before expanding retention."], "hot_tier": {"days": 30, "purpose": "Recent search, dashboards, SOC triage, and active investigations."}, "warm_tier": {"days": 180, "purpose": "Lower-cost searchable evidence and compliance lookback."}}	soc-lead-01	2026-06-21 13:07:44.11835+00
LFC-e577efb74b3b4f76	25	116	422926	30	180	365	12687780	{"cold_tier": {"days": 365, "purpose": "Long-term retention evidence with reduced query expectations."}, "cost_controls": ["Move verbose logs from hot to warm after active investigation period.", "Retain audit, case, evidence, response, compliance, and lifecycle indices longer than noisy telemetry.", "Use lifecycle snapshots to compare growth before expanding retention."], "hot_tier": {"days": 30, "purpose": "Recent search, dashboards, SOC triage, and active investigations."}, "warm_tier": {"days": 180, "purpose": "Lower-cost searchable evidence and compliance lookback."}}	soc-lead-01	2026-06-23 05:05:45.19996+00
LFC-e9c55892910c8816	25	193	669359	30	180	365	20080770	{"cold_tier": {"days": 365, "purpose": "Long-term retention evidence with reduced query expectations."}, "cost_controls": ["Move verbose logs from hot to warm after active investigation period.", "Retain audit, case, evidence, response, compliance, and lifecycle indices longer than noisy telemetry.", "Use lifecycle snapshots to compare growth before expanding retention."], "hot_tier": {"days": 30, "purpose": "Recent search, dashboards, SOC triage, and active investigations."}, "warm_tier": {"days": 180, "purpose": "Lower-cost searchable evidence and compliance lookback."}}	soc-lead-01	2026-06-23 06:45:37.904827+00
LFC-50a3b6d0f84f036e	25	233	752637	30	180	365	22579110	{"cold_tier": {"days": 365, "purpose": "Long-term retention evidence with reduced query expectations."}, "cost_controls": ["Move verbose logs from hot to warm after active investigation period.", "Retain audit, case, evidence, response, compliance, and lifecycle indices longer than noisy telemetry.", "Use lifecycle snapshots to compare growth before expanding retention."], "hot_tier": {"days": 30, "purpose": "Recent search, dashboards, SOC triage, and active investigations."}, "warm_tier": {"days": 180, "purpose": "Lower-cost searchable evidence and compliance lookback."}}	soc-lead-01	2026-06-23 07:54:22.133885+00
LFC-e9f03f5f60fb0b2a	25	549	798453	30	180	365	23953590	{"cold_tier": {"days": 365, "purpose": "Long-term retention evidence with reduced query expectations."}, "cost_controls": ["Move verbose logs from hot to warm after active investigation period.", "Retain audit, case, evidence, response, compliance, and lifecycle indices longer than noisy telemetry.", "Use lifecycle snapshots to compare growth before expanding retention."], "hot_tier": {"days": 30, "purpose": "Recent search, dashboards, SOC triage, and active investigations."}, "warm_tier": {"days": 180, "purpose": "Lower-cost searchable evidence and compliance lookback."}}	soc-lead-01	2026-06-27 13:15:26.649042+00
\.


--
-- Data for Name: ml_feedback; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.ml_feedback (feedback_id, finding_id, alert_id, label, reason, created_at) FROM stdin;
\.


--
-- Data for Name: ml_feedback_queue; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.ml_feedback_queue (feedback_id, alert_id, case_id, rule_id, source_review_id, analyst_label, approved_by, reason, comment, status, created_at) FROM stdin;
MLFB-83ecd5d012cf490c	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	REV-6a630c3e88b14d30	true_positive	soc-lead-01	validated_true_positive	SOC lead approved closure as true positive.	approved	2026-06-24 06:02:07.359383+00
MLFB-7821c646645a47d9	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	REV-fdf4d07fa7cc4008	true_positive	soc-lead-01	validated_true_positive	SOC lead approved closure as true positive.	approved	2026-06-24 06:03:06.892516+00
MLFB-c331769c8b3e4087	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	REV-98bfc4b6478f48db	true_positive	soc-lead-01	validated_true_positive	SOC Lead approved closure as true positive.	approved	2026-06-25 18:28:40.906082+00
MLFB-ea95f6e16e304a78	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	REV-3fcd40006aac4307	true_positive	soc-lead-01	validated_true_positive	SOC Lead approved closure as true positive after reviewing linked case evidence.	approved	2026-06-26 12:13:17.023988+00
MLFB-eea869065b4d4723	RXDR-ALERT-4AADA233	CASE-43e4148cbe6f4004	RXDR-RULE-0001	REV-132998439913497a	false_positive	soc-lead-01	authorized_activity	SOC lead approved false positive and queued label for ML feedback.	approved	2026-06-24 06:02:08.345502+00
MLFB-5a8ebfec44e14a98	RXDR-ALERT-4AADA233	CASE-43e4148cbe6f4004	RXDR-RULE-0001	REV-8ddedb04d6d547d3	false_positive	soc-lead-01	authorized_activity	SOC lead approved false positive and queued label for ML feedback.	approved	2026-06-24 06:03:08.614448+00
MLFB-912a9e8f54ee4e3e	RXDR-ALERT-4AADA233	CASE-43e4148cbe6f4004	RXDR-RULE-0001	REV-5b04005a66704628	true_positive	soc-lead-01	validated_true_positive	SOC Lead approved closure as true positive after reviewing linked case evidence.	approved	2026-06-26 12:18:41.504961+00
MLFB-1c8ed9b209be4996	RXDR-ALERT-D0428198	CASE-85f61a6b262948cd	RXDR-RULE-0001	REV-f0283507c52c4a39	true_positive	soc-lead-01	validated_true_positive	SOC Lead approved closure as true positive after reviewing linked case evidence.	approved	2026-06-27 06:30:37.590383+00
MLFB-962b862468304cff	RXDR-ALERT-E9BCD8A7	CASE-bbf115bd66a24150	RXDR-RULE-0001	REV-d98f86d664784777	true_positive	soc-lead-01	investigation_complete	True positive approved.	approved	2026-06-27 16:40:08.563727+00
MLFB-9c529f0794e140bf	RXDR-ALERT-2EE1EDE8	CASE-e3b9092865d084ee	RXDR-RULE-0001	REV-5a20eaec5a3c4074	true_positive	soc-lead-01	investigation_complete	True positive approved.	approved	2026-06-27 17:51:44.749208+00
MLFB-c33e0b7adbfe4272	RXDR-ALERT-2A3CE315	CASE-5fc18944cc144b09	RXDR-RULE-0001	REV-488069f50bfb4e32	true_positive	soc-lead-01	investigation_complete	good work	approved	2026-06-27 18:14:18.441461+00
MLFB-46d233f7e88e402e	RXDR-ALERT-3488BDF6	CASE-9338369e21c8b49f	RXDR-RULE-0001	REV-426de7763b784230	false_positive	soc-lead-01	authorized_activity	False positive approved.	approved	2026-06-28 17:14:30.344008+00
MLFB-afb313dfb5674a0b	RXDR-ALERT-8447B355	CASE-66db3b649c014e7b	RXDR-RULE-0001	REV-58fe6d1702ff44f8	true_positive	soc-lead-01	investigation_complete	True positive approved.	approved	2026-06-28 17:36:52.172117+00
MLFB-98bfd5c14b99483a	RXDR-ALERT-BDA5CBAD	CASE-4d0788b844a841d2	RXDR-RULE-0001	REV-3b3864fcc6bf4300	true_positive	soc-lead-01	investigation_complete	True positive approved.	approved	2026-06-28 17:47:38.783036+00
MLFB-efda7f5201734925	RXDR-ALERT-BF7584F1	CASE-06d28924c8604d81	RXDR-RULE-0001	REV-f5afb56094cb4408	true_positive	soc-lead-01	investigation_complete	True positive approved.	approved	2026-06-28 17:49:34.460891+00
MLFB-b9bf72e3aa2a46a0	RXDR-ALERT-CF49F6A0	CASE-6abec29366f543fc	RXDR-RULE-0001	REV-8ef9882e73044a4d	true_positive	soc-lead-01	investigation_complete	True positive approved.	approved	2026-06-28 17:50:00.106097+00
MLFB-b1c149a6ae4d4788	RXDR-ALERT-90C20A8C	CASE-4247daea5f574f56	RXDR-RULE-0001	REV-9028f78ad7104272	true_positive	soc-lead-01	investigation_complete	True positive approved.	approved	2026-06-29 04:54:32.947757+00
MLFB-80833d8c809543c3	RXDR-ALERT-27BE618D	CASE-481c81c4d058482a	RXDR-RULE-0001	REV-339dca16605c46e5	true_positive	soc-lead-01	investigation_complete	True positive approved.	approved	2026-06-29 04:55:19.434224+00
MLFB-e242a6d59b85427a	RXDR-ALERT-2C6F9E74	CASE-8152bce13dd1d5da	RXDR-RULE-0001	REV-abd848487eb64e8e	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-29 11:36:18.507452+00
MLFB-00cef8ac76cd466b	RXDR-ALERT-6FDCFCBA	CASE-ff8a2f4c7cbb450d	RXDR-RULE-0001	REV-4c789b79532145aa	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-30 07:26:08.423205+00
MLFB-2461e2be213a4894	RXDR-ALERT-BF7584F1	CASE-06d28924c8604d81	RXDR-RULE-0001	REV-c296033d83ab45c2	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-30 07:38:29.215947+00
MLFB-b9bac0bb85704df1	RXDR-ALERT-D7205A0F	CASE-bded2df93ac842e0	RXDR-RULE-0001	REV-8c0746fdc5734b61	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-30 07:39:04.136823+00
MLFB-1a4919b8f96e431e	RXDR-ALERT-C1881745	CASE-b340ee05ba314e62	RXDR-RULE-0001	REV-8d59d0d9d63a4bb8	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-30 07:40:00.307061+00
MLFB-76f94c2109274a2f	RXDR-ALERT-EEA54797	CASE-752f3f2660204ebf	RXDR-RULE-0001	REV-b7898372d8cd4764	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-30 07:43:02.297852+00
MLFB-2e746d805812447b	RXDR-ALERT-1BE1948A	CASE-2763a82f1e8c4039	RXDR-RULE-0001	REV-beaffec5132c46db	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-30 07:45:34.034198+00
MLFB-5f8610cf7b4b45af	RXDR-ALERT-4E290270	CASE-71bcdca38d3241bf	RXDR-RULE-0001	REV-214ee8ec0d964963	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-30 07:49:27.932479+00
MLFB-3170ae0ada1346d5	RXDR-ALERT-DFFC7C47	CASE-835d1556dcd74173	RXDR-RULE-0001	REV-f429b8d6d09247a5	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-30 08:30:44.020071+00
MLFB-4476ad9afe314d80	RXDR-ALERT-03E12F36	CASE-871826f1d7a74491	RXDR-RULE-0001	REV-cd95bffd89794761	false_positive	soc-lead-01	authorized_activity	SOC Lead approved false positive.	approved	2026-06-30 08:36:47.134708+00
MLFB-ecc5ff5544ce452e	RXDR-ALERT-F47A0025	CASE-2177f1aa09c74efa	RXDR-RULE-0001	REV-181d891383644bea	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-30 09:34:05.218015+00
MLFB-2e184bdcb54540ad	RXDR-ALERT-87E92C5B	\N	RXDR-RULE-0001	REV-2468a19910c04588	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-30 09:50:43.001515+00
MLFB-d8ab6f5ce8ca48b0	RXDR-ALERT-2651F85B	\N	RXDR-RULE-0001	REV-3d20d201164e491f	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-30 09:58:13.149476+00
MLFB-19e1026c52c643a8	RXDR-ALERT-3D985D69	\N	RXDR-RULE-0001	REV-e814134cbf484ade	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-30 10:00:48.197392+00
MLFB-d6c460f4e6104331	RXDR-ALERT-3FC662C4	\N	RXDR-RULE-0001	REV-bbf6924585f94919	true_positive	soc-lead-01	investigation_complete	SOC Lead approved closure as true positive.	approved	2026-06-30 18:03:27.189602+00
\.


--
-- Data for Name: ml_training_runs; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.ml_training_runs (run_id, trigger_type, triggered_by, status, model_name, model_version_before, model_version_after, feedback_count, true_positive_count, false_positive_count, validation_status, promotion_status, created_at) FROM stdin;
MLTRN-d31e0f4dffc04472	manual	ml-engineer-01	completed_simulated	raqeeb_isolation_forest	0.5.0-iforest	0.5.1-iforest-feedback-demo	4	2	2	passed_demo_validation	manual_promotion_required	2026-06-24 06:25:54.646457+00
\.


--
-- Data for Name: response_actions; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.response_actions (action_id, case_id, playbook_id, action_type, title, description, status, requested_by, approved_by, approval_status, created_at, updated_at, executed_at) FROM stdin;
ACT-88e5fb27e469abae	CASE-4247daea5f574f56	PBK-BLOCK-IP-SIM	simulate_ip_block	Simulated governed response	Request approval for simulated response action.	pending_approval	l1-analyst-01	\N	pending	2026-06-27 06:48:32.072363+00	2026-06-27 06:48:32.072363+00	\N
ACT-681797670c066112	CASE-67f09f7b25d13efc	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	Simulated host isolation for brute force investigation	Request approval to simulate host isolation for the active investigation.	executed_simulated	l2-analyst-01	soc-lead-01	approved	2026-06-21 04:59:37.890854+00	2026-06-21 04:59:38.243228+00	2026-06-21 04:59:38.243228+00
ACT-85350842542cfe11	CASE-4247daea5f574f56	PBK-DISABLE-USER-SIM	simulate_user_disable	Simulated governed response	Request approval for simulated response action.	pending_approval	l1-analyst-01	\N	pending	2026-06-27 06:48:50.338546+00	2026-06-27 06:48:50.338546+00	\N
ACT-20683e7152b28c37	CASE-67f09f7b25d13efc	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	phase12-core-dashboard-validation-20260623T050538Z validation response action	Simulated response action created by dashboard validation	executed_simulated	phase12-dashboard-validation	soc-lead-01	approved	2026-06-23 05:05:39.683764+00	2026-06-23 05:05:40.01401+00	2026-06-23 05:05:40.01401+00
ACT-69a437f498a08894	CASE-67f09f7b25d13efc	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	Simulated governed response	Request approval for simulated response action.	pending_approval	l1-analyst-01	\N	pending	2026-06-23 06:44:12.009006+00	2026-06-23 06:44:12.009006+00	\N
ACT-7d79668b1a233ea4	CASE-67f09f7b25d13efc	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	Simulated governed response	Request approval for simulated response action.	pending_approval	l1-analyst-01	\N	pending	2026-06-23 06:44:46.312373+00	2026-06-23 06:44:46.312373+00	\N
ACT-6325af1442cc81df	CASE-67f09f7b25d13efc	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	Simulated governed response	Request approval for simulated response action.	pending_approval	l1-analyst-01	\N	pending	2026-06-23 06:44:48.922245+00	2026-06-23 06:44:48.922245+00	\N
ACT-ff372f0730ea34c5	CASE-4247daea5f574f56	PBK-DISABLE-USER-SIM	simulate_user_disable	Simulated governed response	Request approval for simulated response action.	pending_approval	soc-lead-01	\N	pending	2026-06-27 06:49:22.548101+00	2026-06-27 06:49:22.548101+00	\N
ACT-d6c2dc6e627f3ec4	CASE-f1d59b4a5c1e059b	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	Simulated governed response for CASE-f1d59b4a5c1e059b	Request approval for simulated host isolation from guided Flight 1 workflow.	executed_simulated	l1-analyst-01	soc-lead-01	approved	2026-06-23 07:54:11.614084+00	2026-06-23 07:54:15.355633+00	2026-06-23 07:54:15.355633+00
ACT-f2fa3480d89c3375	CASE-ebbf084629a7f104	PBK-DISABLE-USER-SIM	simulate_user_disable	Simulated governed response	Request approval for simulated response action.	pending_approval	soc-lead-01	\N	pending	2026-06-27 07:43:10.348579+00	2026-06-27 07:43:10.348579+00	\N
ACT-d1a4f3a364e91213	CASE-ebbf084629a7f104	PBK-BLOCK-IP-SIM	simulate_ip_block	Simulated governed response	Request approval for simulated response action.	approved	l1-analyst-01	soc-lead-01	approved	2026-06-23 09:38:44.861427+00	2026-06-23 09:38:53.629922+00	\N
ACT-1a632ece67e47636	CASE-98faf84debed63f4	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	Simulated governed response	Request approval for simulated response action.	rejected	l1-analyst-01	soc-lead-01	rejected	2026-06-26 05:38:26.603076+00	2026-06-27 12:52:27.514214+00	\N
ACT-e68aad1aebff6519	CASE-ebbf084629a7f104	PBK-BLOCK-IP-SIM	simulate_ip_block	Simulated governed response	Request approval for simulated response action.	approved	l1-analyst-01	soc-lead-01	approved	2026-06-23 09:37:25.774722+00	2026-06-23 13:30:30.803083+00	\N
ACT-9138ec085ed1b535	CASE-ebbf084629a7f104	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	Simulated governed response	Request approval for simulated response action.	executed_simulated	l1-analyst-01	soc-lead-01	approved	2026-06-23 09:36:44.774871+00	2026-06-23 13:30:42.26825+00	2026-06-23 13:30:42.26825+00
ACT-54df45095480c18c	CASE-ebbf084629a7f104	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	Simulated governed response	Request approval for simulated response action.	pending_approval	l1-analyst-01	\N	pending	2026-06-23 13:33:43.899648+00	2026-06-23 13:33:43.899648+00	\N
ACT-8a17d39c9e4d8d51	CASE-ebbf084629a7f104	PBK-DISABLE-USER-SIM	simulate_user_disable	Simulated governed response	Request approval for simulated response action.	approved	l1-analyst-01	soc-lead-01	approved	2026-06-23 13:34:01.523083+00	2026-06-23 13:34:06.684353+00	\N
ACT-f218ae02a4b6a4f2	CASE-4247daea5f574f56	PBK-BLOCK-IP-SIM	simulate_ip_block	Simulated governed response	Request approval for simulated response action.	pending_approval	l1-analyst-01	\N	pending	2026-06-27 06:48:23.554938+00	2026-06-27 06:48:23.554938+00	\N
ACT-2eed1656f3e4cd4e	CASE-98faf84debed63f4	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	Governed response action	Response action requested from Response Governance.	rejected	soc-analyst	soc-lead-01	rejected	2026-06-27 12:52:33.485975+00	2026-06-27 13:04:23.02539+00	\N
ACT-4527e806c5e6f97f	CASE-98faf84debed63f4	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	Governed response action	Response action requested from Response Governance.	rejected	soc-analyst	soc-lead-01	rejected	2026-06-27 12:52:40.084409+00	2026-06-27 13:04:49.223003+00	\N
ACT-483190c01f6ea7bc	CASE-98faf84debed63f4	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	Governed response action	Response action requested from Response Governance.	rejected	soc-analyst	soc-lead-01	rejected	2026-06-27 12:52:35.128023+00	2026-06-27 13:07:03.150002+00	\N
ACT-ac2d6430ba8f57be	CASE-98faf84debed63f4	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	Governed response action	Response action requested from Response Governance.	rejected	soc-analyst	soc-lead-01	rejected	2026-06-27 12:52:38.920059+00	2026-06-27 13:07:06.634425+00	\N
ACT-745499a36ddef413	CASE-1a668b3f590a4c43	PBK-BLOCK-IP-SIM	simulate_ip_block	Simulated IP Block for CASE-1a668b3f590a4c43		pending_approval	l1-analyst-01	\N	pending	2026-06-30 06:19:13.054859+00	2026-06-30 06:19:13.054859+00	\N
ACT-9e8a7d3ae49277f1	CASE-bbf115bd66a24150	PBK-DISABLE-USER-SIM	simulate_user_disable	Governed response: Simulated User Disable	Response action requested from Response Governance.	executed_simulated	l1-analyst-01	soc-lead-01	approved	2026-06-27 16:45:01.32103+00	2026-06-27 16:47:29.740489+00	2026-06-27 16:47:29.740489+00
ACT-020c2e0afd880124	CASE-e3b9092865d084ee	PBK-BLOCK-IP-SIM	simulate_ip_block	Governed response: Simulated IP Block	Response action requested from Response Governance.	pending_approval	l1-analyst-01	\N	pending	2026-06-27 17:12:09.463369+00	2026-06-27 17:12:09.463369+00	\N
ACT-b7f305c0a789f3dd	CASE-4116adab30eacb18	PBK-CONTAIN-HOST-SIM	simulate_host_isolation	Workflow polish actor validation	Validate SOC Lead approval actor.	approved	l1-analyst-01	soc-lead-01	approved	2026-06-27 18:33:39.669761+00	2026-06-27 18:33:39.836341+00	\N
ACT-45d3d76b156caa6e	CASE-1ca901663c754e5c	PBK-BLOCK-IP-SIM	simulate_ip_block	Governed response: Simulated IP Block	Response action requested from Response Governance.	pending_approval	l1-analyst-01	\N	pending	2026-06-30 04:22:05.678165+00	2026-06-30 04:22:05.678165+00	\N
ACT-767220dd33ad3c31	CASE-af63d08ff99d85c1	PBK-BLOCK-IP-SIM	simulate_ip_block	Governed response: Simulated IP Block	Response action requested from Response Governance.	pending_approval	l1-analyst-01	\N	pending	2026-06-30 05:35:05.648485+00	2026-06-30 05:35:05.648485+00	\N
ACT-53a9fea052c29e53	CASE-f1d78ceae7be3440	PBK-BLOCK-IP-SIM	simulate_ip_block	Simulated IP Block for CASE-f1d78ceae7be3440		pending_approval	l1-analyst-01	\N	pending	2026-06-30 07:11:27.087059+00	2026-06-30 07:11:27.087059+00	\N
\.


--
-- Data for Name: response_approvals; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.response_approvals (approval_id, action_id, case_id, decision, approver, reason, decided_at) FROM stdin;
APR-f3d07755c9aeb401	ACT-681797670c066112	CASE-67f09f7b25d13efc	approved	soc-lead-01	Approved for simulated containment validation only.	2026-06-21 04:59:38.067495+00
APR-134485860eb6d0f9	ACT-20683e7152b28c37	CASE-67f09f7b25d13efc	approved	soc-lead-01	phase12-core-dashboard-validation-20260623T050538Z dashboard validation approval	2026-06-23 05:05:39.885658+00
APR-c08cb578f5fe318a	ACT-d6c2dc6e627f3ec4	CASE-f1d59b4a5c1e059b	approved	soc-lead-01		2026-06-23 07:54:13.611889+00
APR-d4a90a0e66b19870	ACT-e68aad1aebff6519	CASE-ebbf084629a7f104	approved	soc-lead-01	Phase 12 dashboard action	2026-06-23 09:38:30.769177+00
APR-86b690b696f5b927	ACT-d1a4f3a364e91213	CASE-ebbf084629a7f104	approved	soc-lead-01	Phase 12 dashboard action	2026-06-23 09:38:53.629922+00
APR-e6d1deb169dcad3f	ACT-9138ec085ed1b535	CASE-ebbf084629a7f104	approved	soc-lead-01	Phase 12 dashboard action	2026-06-23 09:39:02.564798+00
APR-9ceb3b465818f9b3	ACT-e68aad1aebff6519	CASE-ebbf084629a7f104	rejected	soc-lead-01	Phase 12 dashboard action	2026-06-23 13:30:23.84058+00
APR-c4ac6dc62d88ac96	ACT-e68aad1aebff6519	CASE-ebbf084629a7f104	approved	soc-lead-01	Phase 12 dashboard action	2026-06-23 13:30:30.803083+00
APR-c5d0dd7f0f5bdeed	ACT-9138ec085ed1b535	CASE-ebbf084629a7f104	approved	soc-lead-01	Phase 12 dashboard action	2026-06-23 13:30:37.369343+00
APR-cfd26855fd2b9ffc	ACT-8a17d39c9e4d8d51	CASE-ebbf084629a7f104	approved	soc-lead-01	Phase 12 dashboard action	2026-06-23 13:34:06.684353+00
APR-e288ed8dbdfcd255	ACT-1a632ece67e47636	CASE-98faf84debed63f4	rejected	soc-lead-01	SOC Lead rejected response action.	2026-06-27 12:52:27.514214+00
APR-4d805bf0eef816c7	ACT-2eed1656f3e4cd4e	CASE-98faf84debed63f4	rejected	soc-lead-01	Dashboard response governance action	2026-06-27 13:04:23.02539+00
APR-45687fc0f2bda51e	ACT-4527e806c5e6f97f	CASE-98faf84debed63f4	rejected	soc-lead-01	Dashboard response governance action	2026-06-27 13:04:49.223003+00
APR-02f0748d03e1fe63	ACT-483190c01f6ea7bc	CASE-98faf84debed63f4	rejected	soc-lead-01	Dashboard response governance action	2026-06-27 13:07:03.150002+00
APR-a8cc958f054c80d8	ACT-ac2d6430ba8f57be	CASE-98faf84debed63f4	rejected	soc-lead-01	Dashboard response governance action	2026-06-27 13:07:06.634425+00
APR-2ce83be44d181eaf	ACT-9e8a7d3ae49277f1	CASE-bbf115bd66a24150	approved	soc-lead-01	Dashboard response governance action	2026-06-27 16:46:42.885196+00
APR-e23261c920e6ac74	ACT-b7f305c0a789f3dd	CASE-4116adab30eacb18	approved	soc-lead-01	Validate SOC Lead governance actor.	2026-06-27 18:33:39.836341+00
\.


--
-- Data for Name: response_governance; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.response_governance (governance_id, action_id, case_id, control, decision, actor, details, created_at) FROM stdin;
GOV-11552bea9a36d350	ACT-681797670c066112	CASE-67f09f7b25d13efc	human_approval_required	pending	l2-analyst-01	{"case": {"assigned_to": "l2-analyst-01", "case_id": "CASE-67f09f7b25d13efc", "created_at": "2026-06-21T04:30:12.284137+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-3D59C194", "status": "investigating", "title": "Phase 7 validation case from brute force alert", "updated_at": "2026-06-21T04:30:12.551967+00:00", "version": 2}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-21 04:59:37.932478+00
GOV-9fa668c6616ee0c5	ACT-681797670c066112	CASE-67f09f7b25d13efc	human_approval_decision	approved	soc-lead-01	{"approval_id": "APR-f3d07755c9aeb401", "current": {"action_id": "ACT-681797670c066112", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-67f09f7b25d13efc", "created_at": "2026-06-21T04:59:37.890854+00:00", "description": "Request approval to simulate host isolation for the active investigation.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l2-analyst-01", "status": "approved", "title": "Simulated host isolation for brute force investigation", "updated_at": "2026-06-21T04:59:38.067495+00:00"}, "previous": {"action_id": "ACT-681797670c066112", "action_type": "simulate_host_isolation", "approval_status": "pending", "approved_by": null, "case_id": "CASE-67f09f7b25d13efc", "created_at": "2026-06-21T04:59:37.890854+00:00", "description": "Request approval to simulate host isolation for the active investigation.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l2-analyst-01", "status": "pending_approval", "title": "Simulated host isolation for brute force investigation", "updated_at": "2026-06-21T04:59:37.890854+00:00"}, "reason": "Approved for simulated containment validation only."}	2026-06-21 04:59:38.115616+00
GOV-052a1f0a0509b941	ACT-681797670c066112	CASE-67f09f7b25d13efc	simulated_execution_only	executed_simulated	soc-lead-01	{"current": {"action_id": "ACT-681797670c066112", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-67f09f7b25d13efc", "created_at": "2026-06-21T04:59:37.890854+00:00", "description": "Request approval to simulate host isolation for the active investigation.", "executed_at": "2026-06-21T04:59:38.243228+00:00", "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l2-analyst-01", "status": "executed_simulated", "title": "Simulated host isolation for brute force investigation", "updated_at": "2026-06-21T04:59:38.243228+00:00"}, "previous": {"action_id": "ACT-681797670c066112", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-67f09f7b25d13efc", "created_at": "2026-06-21T04:59:37.890854+00:00", "description": "Request approval to simulate host isolation for the active investigation.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l2-analyst-01", "status": "approved", "title": "Simulated host isolation for brute force investigation", "updated_at": "2026-06-21T04:59:38.067495+00:00"}, "simulated_result": {"action_type": "simulate_host_isolation", "execution_mode": "simulated", "result": "success", "safety_control": "No real endpoint, firewall, identity, or network control was modified."}}	2026-06-21 04:59:38.279007+00
GOV-aceb3268b7753a74	ACT-20683e7152b28c37	CASE-67f09f7b25d13efc	human_approval_required	pending	phase12-dashboard-validation	{"case": {"assigned_to": "l2-analyst-01", "case_id": "CASE-67f09f7b25d13efc", "created_at": "2026-06-21T04:30:12.284137+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-3D59C194", "status": "investigating", "title": "phase12-core-dashboard-validation-20260623T050538Z validation case", "updated_at": "2026-06-23T05:05:39.383710+00:00", "version": 4}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-23 05:05:39.716467+00
GOV-f8872647b1e762d5	ACT-20683e7152b28c37	CASE-67f09f7b25d13efc	human_approval_decision	approved	soc-lead-01	{"approval_id": "APR-134485860eb6d0f9", "current": {"action_id": "ACT-20683e7152b28c37", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-67f09f7b25d13efc", "created_at": "2026-06-23T05:05:39.683764+00:00", "description": "Simulated response action created by dashboard validation", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "phase12-dashboard-validation", "status": "approved", "title": "phase12-core-dashboard-validation-20260623T050538Z validation response action", "updated_at": "2026-06-23T05:05:39.885658+00:00"}, "previous": {"action_id": "ACT-20683e7152b28c37", "action_type": "simulate_host_isolation", "approval_status": "pending", "approved_by": null, "case_id": "CASE-67f09f7b25d13efc", "created_at": "2026-06-23T05:05:39.683764+00:00", "description": "Simulated response action created by dashboard validation", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "phase12-dashboard-validation", "status": "pending_approval", "title": "phase12-core-dashboard-validation-20260623T050538Z validation response action", "updated_at": "2026-06-23T05:05:39.683764+00:00"}, "reason": "phase12-core-dashboard-validation-20260623T050538Z dashboard validation approval"}	2026-06-23 05:05:39.932256+00
GOV-77b70b382ccf8622	ACT-20683e7152b28c37	CASE-67f09f7b25d13efc	simulated_execution_only	executed_simulated	soc-lead-01	{"current": {"action_id": "ACT-20683e7152b28c37", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-67f09f7b25d13efc", "created_at": "2026-06-23T05:05:39.683764+00:00", "description": "Simulated response action created by dashboard validation", "executed_at": "2026-06-23T05:05:40.014010+00:00", "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "phase12-dashboard-validation", "status": "executed_simulated", "title": "phase12-core-dashboard-validation-20260623T050538Z validation response action", "updated_at": "2026-06-23T05:05:40.014010+00:00"}, "previous": {"action_id": "ACT-20683e7152b28c37", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-67f09f7b25d13efc", "created_at": "2026-06-23T05:05:39.683764+00:00", "description": "Simulated response action created by dashboard validation", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "phase12-dashboard-validation", "status": "approved", "title": "phase12-core-dashboard-validation-20260623T050538Z validation response action", "updated_at": "2026-06-23T05:05:39.885658+00:00"}, "simulated_result": {"action_type": "simulate_host_isolation", "execution_mode": "simulated", "result": "success", "safety_control": "No real endpoint, firewall, identity, or network control was modified."}}	2026-06-23 05:05:40.044976+00
GOV-e388c185c8c35e90	ACT-69a437f498a08894	CASE-67f09f7b25d13efc	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l2-analyst-01", "case_id": "CASE-67f09f7b25d13efc", "created_at": "2026-06-21T04:30:12.284137+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-3D59C194", "status": "open", "title": "phase12-core-dashboard-validation-20260623T050538Z validation case", "updated_at": "2026-06-23T06:43:16.959708+00:00", "version": 5}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-23 06:44:12.045471+00
GOV-47e5a6461a368ee5	ACT-7d79668b1a233ea4	CASE-67f09f7b25d13efc	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l2-analyst-01", "case_id": "CASE-67f09f7b25d13efc", "created_at": "2026-06-21T04:30:12.284137+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-3D59C194", "status": "open", "title": "phase12-core-dashboard-validation-20260623T050538Z validation case", "updated_at": "2026-06-23T06:43:16.959708+00:00", "version": 5}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-23 06:44:46.345725+00
GOV-5468435f8b946e23	ACT-6325af1442cc81df	CASE-67f09f7b25d13efc	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l2-analyst-01", "case_id": "CASE-67f09f7b25d13efc", "created_at": "2026-06-21T04:30:12.284137+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-3D59C194", "status": "open", "title": "phase12-core-dashboard-validation-20260623T050538Z validation case", "updated_at": "2026-06-23T06:43:16.959708+00:00", "version": 5}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-23 06:44:48.954543+00
GOV-73ea2cfe77924b5b	ACT-d6c2dc6e627f3ec4	CASE-f1d59b4a5c1e059b	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-f1d59b4a5c1e059b", "created_at": "2026-06-23T07:54:08.995901+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-BF761B85", "status": "open", "title": "Investigation for RXDR-ALERT-BF761B85", "updated_at": "2026-06-23T07:54:08.995901+00:00", "version": 1}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-23 07:54:11.650428+00
GOV-4618868dd2fb9d06	ACT-d6c2dc6e627f3ec4	CASE-f1d59b4a5c1e059b	human_approval_decision	approved	soc-lead-01	{"approval_id": "APR-c08cb578f5fe318a", "current": {"action_id": "ACT-d6c2dc6e627f3ec4", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-f1d59b4a5c1e059b", "created_at": "2026-06-23T07:54:11.614084+00:00", "description": "Request approval for simulated host isolation from guided Flight 1 workflow.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Simulated governed response for CASE-f1d59b4a5c1e059b", "updated_at": "2026-06-23T07:54:13.611889+00:00"}, "previous": {"action_id": "ACT-d6c2dc6e627f3ec4", "action_type": "simulate_host_isolation", "approval_status": "pending", "approved_by": null, "case_id": "CASE-f1d59b4a5c1e059b", "created_at": "2026-06-23T07:54:11.614084+00:00", "description": "Request approval for simulated host isolation from guided Flight 1 workflow.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "pending_approval", "title": "Simulated governed response for CASE-f1d59b4a5c1e059b", "updated_at": "2026-06-23T07:54:11.614084+00:00"}, "reason": ""}	2026-06-23 07:54:13.657442+00
GOV-b30f5641c3fd0c2d	ACT-d6c2dc6e627f3ec4	CASE-f1d59b4a5c1e059b	simulated_execution_only	executed_simulated	soc-lead-01	{"current": {"action_id": "ACT-d6c2dc6e627f3ec4", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-f1d59b4a5c1e059b", "created_at": "2026-06-23T07:54:11.614084+00:00", "description": "Request approval for simulated host isolation from guided Flight 1 workflow.", "executed_at": "2026-06-23T07:54:15.355633+00:00", "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "executed_simulated", "title": "Simulated governed response for CASE-f1d59b4a5c1e059b", "updated_at": "2026-06-23T07:54:15.355633+00:00"}, "previous": {"action_id": "ACT-d6c2dc6e627f3ec4", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-f1d59b4a5c1e059b", "created_at": "2026-06-23T07:54:11.614084+00:00", "description": "Request approval for simulated host isolation from guided Flight 1 workflow.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Simulated governed response for CASE-f1d59b4a5c1e059b", "updated_at": "2026-06-23T07:54:13.611889+00:00"}, "simulated_result": {"action_type": "simulate_host_isolation", "execution_mode": "simulated", "result": "success", "safety_control": "No real endpoint, firewall, identity, or network control was modified."}}	2026-06-23 07:54:15.389455+00
GOV-d6cc000147e24f50	ACT-9138ec085ed1b535	CASE-ebbf084629a7f104	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:34:21.818680+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-8D007DB8", "status": "open", "title": "Investigation for RXDR-ALERT-8D007DB8", "updated_at": "2026-06-23T09:35:23.936322+00:00", "version": 4}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-23 09:36:44.808346+00
GOV-e2ef6cd355b3ba44	ACT-e68aad1aebff6519	CASE-ebbf084629a7f104	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:34:21.818680+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-8D007DB8", "status": "open", "title": "Investigation for RXDR-ALERT-8D007DB8", "updated_at": "2026-06-23T09:35:23.936322+00:00", "version": 4}, "playbook": {"action_type": "simulate_ip_block", "approval_required": true, "description": "Simulates a firewall/IP block request and execution without changing network controls.", "name": "Simulated IP Block", "playbook_id": "PBK-BLOCK-IP-SIM", "risk_level": "medium"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-23 09:37:25.806653+00
GOV-5a7c7b5628971610	ACT-e68aad1aebff6519	CASE-ebbf084629a7f104	human_approval_decision	approved	soc-lead-01	{"approval_id": "APR-d4a90a0e66b19870", "current": {"action_id": "ACT-e68aad1aebff6519", "action_type": "simulate_ip_block", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:37:25.774722+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-BLOCK-IP-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Simulated governed response", "updated_at": "2026-06-23T09:38:30.769177+00:00"}, "previous": {"action_id": "ACT-e68aad1aebff6519", "action_type": "simulate_ip_block", "approval_status": "pending", "approved_by": null, "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:37:25.774722+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-BLOCK-IP-SIM", "requested_by": "l1-analyst-01", "status": "pending_approval", "title": "Simulated governed response", "updated_at": "2026-06-23T09:37:25.774722+00:00"}, "reason": "Phase 12 dashboard action"}	2026-06-23 09:38:30.817142+00
GOV-d808b8e32a15cc11	ACT-d1a4f3a364e91213	CASE-ebbf084629a7f104	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:34:21.818680+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-8D007DB8", "status": "open", "title": "Investigation for RXDR-ALERT-8D007DB8", "updated_at": "2026-06-23T09:35:23.936322+00:00", "version": 4}, "playbook": {"action_type": "simulate_ip_block", "approval_required": true, "description": "Simulates a firewall/IP block request and execution without changing network controls.", "name": "Simulated IP Block", "playbook_id": "PBK-BLOCK-IP-SIM", "risk_level": "medium"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-23 09:38:44.892612+00
GOV-4ae4a29040051f07	ACT-d1a4f3a364e91213	CASE-ebbf084629a7f104	human_approval_decision	approved	soc-lead-01	{"approval_id": "APR-86b690b696f5b927", "current": {"action_id": "ACT-d1a4f3a364e91213", "action_type": "simulate_ip_block", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:38:44.861427+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-BLOCK-IP-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Simulated governed response", "updated_at": "2026-06-23T09:38:53.629922+00:00"}, "previous": {"action_id": "ACT-d1a4f3a364e91213", "action_type": "simulate_ip_block", "approval_status": "pending", "approved_by": null, "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:38:44.861427+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-BLOCK-IP-SIM", "requested_by": "l1-analyst-01", "status": "pending_approval", "title": "Simulated governed response", "updated_at": "2026-06-23T09:38:44.861427+00:00"}, "reason": "Phase 12 dashboard action"}	2026-06-23 09:38:53.681424+00
GOV-2e914b580d7a2b24	ACT-9138ec085ed1b535	CASE-ebbf084629a7f104	human_approval_decision	approved	soc-lead-01	{"approval_id": "APR-e6d1deb169dcad3f", "current": {"action_id": "ACT-9138ec085ed1b535", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:36:44.774871+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Simulated governed response", "updated_at": "2026-06-23T09:39:02.564798+00:00"}, "previous": {"action_id": "ACT-9138ec085ed1b535", "action_type": "simulate_host_isolation", "approval_status": "pending", "approved_by": null, "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:36:44.774871+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "pending_approval", "title": "Simulated governed response", "updated_at": "2026-06-23T09:36:44.774871+00:00"}, "reason": "Phase 12 dashboard action"}	2026-06-23 09:39:02.621542+00
GOV-1acde74effa79ce1	ACT-e68aad1aebff6519	CASE-ebbf084629a7f104	human_approval_decision	rejected	soc-lead-01	{"approval_id": "APR-9ceb3b465818f9b3", "current": {"action_id": "ACT-e68aad1aebff6519", "action_type": "simulate_ip_block", "approval_status": "rejected", "approved_by": "soc-lead-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:37:25.774722+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-BLOCK-IP-SIM", "requested_by": "l1-analyst-01", "status": "rejected", "title": "Simulated governed response", "updated_at": "2026-06-23T13:30:23.840580+00:00"}, "previous": {"action_id": "ACT-e68aad1aebff6519", "action_type": "simulate_ip_block", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:37:25.774722+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-BLOCK-IP-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Simulated governed response", "updated_at": "2026-06-23T09:38:30.769177+00:00"}, "reason": "Phase 12 dashboard action"}	2026-06-23 13:30:23.889492+00
GOV-ddd082f229177230	ACT-e68aad1aebff6519	CASE-ebbf084629a7f104	human_approval_decision	approved	soc-lead-01	{"approval_id": "APR-c4ac6dc62d88ac96", "current": {"action_id": "ACT-e68aad1aebff6519", "action_type": "simulate_ip_block", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:37:25.774722+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-BLOCK-IP-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Simulated governed response", "updated_at": "2026-06-23T13:30:30.803083+00:00"}, "previous": {"action_id": "ACT-e68aad1aebff6519", "action_type": "simulate_ip_block", "approval_status": "rejected", "approved_by": "soc-lead-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:37:25.774722+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-BLOCK-IP-SIM", "requested_by": "l1-analyst-01", "status": "rejected", "title": "Simulated governed response", "updated_at": "2026-06-23T13:30:23.840580+00:00"}, "reason": "Phase 12 dashboard action"}	2026-06-23 13:30:30.85475+00
GOV-fd65d6ba29930840	ACT-88e5fb27e469abae	CASE-4247daea5f574f56	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-4247daea5f574f56", "created_at": "2026-06-22T11:14:48.600649+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-90C20A8C", "status": "open", "title": "Investigation for RXDR-ALERT-90C20A8C", "updated_at": "2026-06-27T06:35:39.889023+00:00", "version": 13}, "playbook": {"action_type": "simulate_ip_block", "approval_required": true, "description": "Simulates a firewall/IP block request and execution without changing network controls.", "name": "Simulated IP Block", "playbook_id": "PBK-BLOCK-IP-SIM", "risk_level": "medium"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-27 06:48:32.106113+00
GOV-114a436665dd34a6	ACT-9138ec085ed1b535	CASE-ebbf084629a7f104	human_approval_decision	approved	soc-lead-01	{"approval_id": "APR-c5d0dd7f0f5bdeed", "current": {"action_id": "ACT-9138ec085ed1b535", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:36:44.774871+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Simulated governed response", "updated_at": "2026-06-23T13:30:37.369343+00:00"}, "previous": {"action_id": "ACT-9138ec085ed1b535", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:36:44.774871+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Simulated governed response", "updated_at": "2026-06-23T09:39:02.564798+00:00"}, "reason": "Phase 12 dashboard action"}	2026-06-23 13:30:37.414689+00
GOV-2d3f158a8c926e25	ACT-9138ec085ed1b535	CASE-ebbf084629a7f104	simulated_execution_only	executed_simulated	l1-analyst-01	{"current": {"action_id": "ACT-9138ec085ed1b535", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:36:44.774871+00:00", "description": "Request approval for simulated response action.", "executed_at": "2026-06-23T13:30:42.268250+00:00", "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "executed_simulated", "title": "Simulated governed response", "updated_at": "2026-06-23T13:30:42.268250+00:00"}, "previous": {"action_id": "ACT-9138ec085ed1b535", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:36:44.774871+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Simulated governed response", "updated_at": "2026-06-23T13:30:37.369343+00:00"}, "simulated_result": {"action_type": "simulate_host_isolation", "execution_mode": "simulated", "result": "success", "safety_control": "No real endpoint, firewall, identity, or network control was modified."}}	2026-06-23 13:30:42.298097+00
GOV-26821b1d636f59ab	ACT-54df45095480c18c	CASE-ebbf084629a7f104	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:34:21.818680+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-8D007DB8", "status": "open", "title": "Investigation for RXDR-ALERT-8D007DB8", "updated_at": "2026-06-23T13:33:08.469962+00:00", "version": 5}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-23 13:33:43.933404+00
GOV-68c1d6187a036d04	ACT-8a17d39c9e4d8d51	CASE-ebbf084629a7f104	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:34:21.818680+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-8D007DB8", "status": "open", "title": "Investigation for RXDR-ALERT-8D007DB8", "updated_at": "2026-06-23T13:33:08.469962+00:00", "version": 5}, "playbook": {"action_type": "simulate_user_disable", "approval_required": true, "description": "Simulates an identity disable workflow without changing an identity provider.", "name": "Simulated User Disable", "playbook_id": "PBK-DISABLE-USER-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-23 13:34:01.55441+00
GOV-3fa7e6f453abcb1f	ACT-8a17d39c9e4d8d51	CASE-ebbf084629a7f104	human_approval_decision	approved	soc-lead-01	{"approval_id": "APR-cfd26855fd2b9ffc", "current": {"action_id": "ACT-8a17d39c9e4d8d51", "action_type": "simulate_user_disable", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T13:34:01.523083+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-DISABLE-USER-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Simulated governed response", "updated_at": "2026-06-23T13:34:06.684353+00:00"}, "previous": {"action_id": "ACT-8a17d39c9e4d8d51", "action_type": "simulate_user_disable", "approval_status": "pending", "approved_by": null, "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T13:34:01.523083+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-DISABLE-USER-SIM", "requested_by": "l1-analyst-01", "status": "pending_approval", "title": "Simulated governed response", "updated_at": "2026-06-23T13:34:01.523083+00:00"}, "reason": "Phase 12 dashboard action"}	2026-06-23 13:34:06.738523+00
GOV-cb14f844f49e98d1	ACT-1a632ece67e47636	CASE-98faf84debed63f4	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-23T17:24:41.977917+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-413E96DC", "status": "open", "title": "Investigation for RXDR-ALERT-413E96DC", "updated_at": "2026-06-23T17:24:41.977917+00:00", "version": 1}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-26 05:38:26.640457+00
GOV-df93fa60c2fff6e4	ACT-f218ae02a4b6a4f2	CASE-4247daea5f574f56	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-4247daea5f574f56", "created_at": "2026-06-22T11:14:48.600649+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-90C20A8C", "status": "open", "title": "Investigation for RXDR-ALERT-90C20A8C", "updated_at": "2026-06-27T06:35:39.889023+00:00", "version": 13}, "playbook": {"action_type": "simulate_ip_block", "approval_required": true, "description": "Simulates a firewall/IP block request and execution without changing network controls.", "name": "Simulated IP Block", "playbook_id": "PBK-BLOCK-IP-SIM", "risk_level": "medium"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-27 06:48:23.598679+00
GOV-329008a78ad1b603	ACT-85350842542cfe11	CASE-4247daea5f574f56	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-4247daea5f574f56", "created_at": "2026-06-22T11:14:48.600649+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-90C20A8C", "status": "open", "title": "Investigation for RXDR-ALERT-90C20A8C", "updated_at": "2026-06-27T06:35:39.889023+00:00", "version": 13}, "playbook": {"action_type": "simulate_user_disable", "approval_required": true, "description": "Simulates an identity disable workflow without changing an identity provider.", "name": "Simulated User Disable", "playbook_id": "PBK-DISABLE-USER-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-27 06:48:50.371072+00
GOV-f2a8ff7639fa6719	ACT-ff372f0730ea34c5	CASE-4247daea5f574f56	human_approval_required	pending	soc-lead-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-4247daea5f574f56", "created_at": "2026-06-22T11:14:48.600649+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-90C20A8C", "status": "open", "title": "Investigation for RXDR-ALERT-90C20A8C", "updated_at": "2026-06-27T06:35:39.889023+00:00", "version": 13}, "playbook": {"action_type": "simulate_user_disable", "approval_required": true, "description": "Simulates an identity disable workflow without changing an identity provider.", "name": "Simulated User Disable", "playbook_id": "PBK-DISABLE-USER-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-27 06:49:22.580708+00
GOV-7d66cf733aa47924	ACT-f2fa3480d89c3375	CASE-ebbf084629a7f104	human_approval_required	pending	soc-lead-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-ebbf084629a7f104", "created_at": "2026-06-23T09:34:21.818680+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-8D007DB8", "status": "returned_to_investigation", "title": "Investigation for RXDR-ALERT-8D007DB8", "updated_at": "2026-06-27T06:47:25.763124+00:00", "version": 5}, "playbook": {"action_type": "simulate_user_disable", "approval_required": true, "description": "Simulates an identity disable workflow without changing an identity provider.", "name": "Simulated User Disable", "playbook_id": "PBK-DISABLE-USER-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-27 07:43:10.383307+00
GOV-1eaea5434dda1929	ACT-1a632ece67e47636	CASE-98faf84debed63f4	human_approval_decision	rejected	soc-lead-01	{"approval_id": "APR-e288ed8dbdfcd255", "current": {"action_id": "ACT-1a632ece67e47636", "action_type": "simulate_host_isolation", "approval_status": "rejected", "approved_by": "soc-lead-01", "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-26T05:38:26.603076+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "rejected", "title": "Simulated governed response", "updated_at": "2026-06-27T12:52:27.514214+00:00"}, "previous": {"action_id": "ACT-1a632ece67e47636", "action_type": "simulate_host_isolation", "approval_status": "pending", "approved_by": null, "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-26T05:38:26.603076+00:00", "description": "Request approval for simulated response action.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "pending_approval", "title": "Simulated governed response", "updated_at": "2026-06-26T05:38:26.603076+00:00"}, "reason": "SOC Lead rejected response action."}	2026-06-27 12:52:27.56934+00
GOV-67033c6d04fb4c39	ACT-2eed1656f3e4cd4e	CASE-98faf84debed63f4	human_approval_required	pending	soc-analyst	{"case": {"assigned_to": "soc-lead-01", "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-23T17:24:41.977917+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-413E96DC", "status": "open", "title": "Investigation for RXDR-ALERT-413E96DC", "updated_at": "2026-06-27T07:46:29.233893+00:00", "version": 5}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-27 12:52:33.523337+00
GOV-b778f09ad51bc4b4	ACT-483190c01f6ea7bc	CASE-98faf84debed63f4	human_approval_required	pending	soc-analyst	{"case": {"assigned_to": "soc-lead-01", "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-23T17:24:41.977917+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-413E96DC", "status": "open", "title": "Investigation for RXDR-ALERT-413E96DC", "updated_at": "2026-06-27T07:46:29.233893+00:00", "version": 5}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-27 12:52:35.158166+00
GOV-9829850f3b37d0f7	ACT-ac2d6430ba8f57be	CASE-98faf84debed63f4	human_approval_required	pending	soc-analyst	{"case": {"assigned_to": "soc-lead-01", "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-23T17:24:41.977917+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-413E96DC", "status": "open", "title": "Investigation for RXDR-ALERT-413E96DC", "updated_at": "2026-06-27T07:46:29.233893+00:00", "version": 5}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-27 12:52:38.949855+00
GOV-f24f38c5acae59b8	ACT-4527e806c5e6f97f	CASE-98faf84debed63f4	human_approval_required	pending	soc-analyst	{"case": {"assigned_to": "soc-lead-01", "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-23T17:24:41.977917+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-413E96DC", "status": "open", "title": "Investigation for RXDR-ALERT-413E96DC", "updated_at": "2026-06-27T07:46:29.233893+00:00", "version": 5}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-27 12:52:40.113871+00
GOV-92e1e711dada42d6	ACT-2eed1656f3e4cd4e	CASE-98faf84debed63f4	human_approval_decision	rejected	soc-lead-01	{"approval_id": "APR-4d805bf0eef816c7", "current": {"action_id": "ACT-2eed1656f3e4cd4e", "action_type": "simulate_host_isolation", "approval_status": "rejected", "approved_by": "soc-lead-01", "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-27T12:52:33.485975+00:00", "description": "Response action requested from Response Governance.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "soc-analyst", "status": "rejected", "title": "Governed response action", "updated_at": "2026-06-27T13:04:23.025390+00:00"}, "previous": {"action_id": "ACT-2eed1656f3e4cd4e", "action_type": "simulate_host_isolation", "approval_status": "pending", "approved_by": null, "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-27T12:52:33.485975+00:00", "description": "Response action requested from Response Governance.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "soc-analyst", "status": "pending_approval", "title": "Governed response action", "updated_at": "2026-06-27T12:52:33.485975+00:00"}, "reason": "Dashboard response governance action"}	2026-06-27 13:04:23.075426+00
GOV-a49e59bb91ffe8a1	ACT-4527e806c5e6f97f	CASE-98faf84debed63f4	human_approval_decision	rejected	soc-lead-01	{"approval_id": "APR-45687fc0f2bda51e", "current": {"action_id": "ACT-4527e806c5e6f97f", "action_type": "simulate_host_isolation", "approval_status": "rejected", "approved_by": "soc-lead-01", "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-27T12:52:40.084409+00:00", "description": "Response action requested from Response Governance.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "soc-analyst", "status": "rejected", "title": "Governed response action", "updated_at": "2026-06-27T13:04:49.223003+00:00"}, "previous": {"action_id": "ACT-4527e806c5e6f97f", "action_type": "simulate_host_isolation", "approval_status": "pending", "approved_by": null, "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-27T12:52:40.084409+00:00", "description": "Response action requested from Response Governance.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "soc-analyst", "status": "pending_approval", "title": "Governed response action", "updated_at": "2026-06-27T12:52:40.084409+00:00"}, "reason": "Dashboard response governance action"}	2026-06-27 13:04:49.265958+00
GOV-446f7900cebf6c89	ACT-483190c01f6ea7bc	CASE-98faf84debed63f4	human_approval_decision	rejected	soc-lead-01	{"approval_id": "APR-02f0748d03e1fe63", "current": {"action_id": "ACT-483190c01f6ea7bc", "action_type": "simulate_host_isolation", "approval_status": "rejected", "approved_by": "soc-lead-01", "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-27T12:52:35.128023+00:00", "description": "Response action requested from Response Governance.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "soc-analyst", "status": "rejected", "title": "Governed response action", "updated_at": "2026-06-27T13:07:03.150002+00:00"}, "previous": {"action_id": "ACT-483190c01f6ea7bc", "action_type": "simulate_host_isolation", "approval_status": "pending", "approved_by": null, "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-27T12:52:35.128023+00:00", "description": "Response action requested from Response Governance.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "soc-analyst", "status": "pending_approval", "title": "Governed response action", "updated_at": "2026-06-27T12:52:35.128023+00:00"}, "reason": "Dashboard response governance action"}	2026-06-27 13:07:03.194635+00
GOV-cd5b327a00f3fa7d	ACT-ac2d6430ba8f57be	CASE-98faf84debed63f4	human_approval_decision	rejected	soc-lead-01	{"approval_id": "APR-a8cc958f054c80d8", "current": {"action_id": "ACT-ac2d6430ba8f57be", "action_type": "simulate_host_isolation", "approval_status": "rejected", "approved_by": "soc-lead-01", "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-27T12:52:38.920059+00:00", "description": "Response action requested from Response Governance.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "soc-analyst", "status": "rejected", "title": "Governed response action", "updated_at": "2026-06-27T13:07:06.634425+00:00"}, "previous": {"action_id": "ACT-ac2d6430ba8f57be", "action_type": "simulate_host_isolation", "approval_status": "pending", "approved_by": null, "case_id": "CASE-98faf84debed63f4", "created_at": "2026-06-27T12:52:38.920059+00:00", "description": "Response action requested from Response Governance.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "soc-analyst", "status": "pending_approval", "title": "Governed response action", "updated_at": "2026-06-27T12:52:38.920059+00:00"}, "reason": "Dashboard response governance action"}	2026-06-27 13:07:06.683336+00
GOV-41d70a112b92731d	ACT-9e8a7d3ae49277f1	CASE-bbf115bd66a24150	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l2-analyst-01", "case_id": "CASE-bbf115bd66a24150", "created_at": "2026-06-27T16:39:55.532275+00:00", "priority": "P2", "severity": "high", "source_alert_id": "RXDR-ALERT-E9BCD8A7", "status": "closed_approved", "title": "Investigation for RXDR-ALERT-E9BCD8A7", "updated_at": "2026-06-27T16:40:08.797602+00:00", "version": 1}, "playbook": {"action_type": "simulate_user_disable", "approval_required": true, "description": "Simulates an identity disable workflow without changing an identity provider.", "name": "Simulated User Disable", "playbook_id": "PBK-DISABLE-USER-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-27 16:45:01.352369+00
GOV-aab029f479f19a27	ACT-9e8a7d3ae49277f1	CASE-bbf115bd66a24150	human_approval_decision	approved	soc-lead-01	{"approval_id": "APR-2ce83be44d181eaf", "current": {"action_id": "ACT-9e8a7d3ae49277f1", "action_type": "simulate_user_disable", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-bbf115bd66a24150", "created_at": "2026-06-27T16:45:01.321030+00:00", "description": "Response action requested from Response Governance.", "executed_at": null, "playbook_id": "PBK-DISABLE-USER-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Governed response: Simulated User Disable", "updated_at": "2026-06-27T16:46:42.885196+00:00"}, "previous": {"action_id": "ACT-9e8a7d3ae49277f1", "action_type": "simulate_user_disable", "approval_status": "pending", "approved_by": null, "case_id": "CASE-bbf115bd66a24150", "created_at": "2026-06-27T16:45:01.321030+00:00", "description": "Response action requested from Response Governance.", "executed_at": null, "playbook_id": "PBK-DISABLE-USER-SIM", "requested_by": "l1-analyst-01", "status": "pending_approval", "title": "Governed response: Simulated User Disable", "updated_at": "2026-06-27T16:45:01.321030+00:00"}, "reason": "Dashboard response governance action"}	2026-06-27 16:46:42.930862+00
GOV-4f5ff134171a552f	ACT-9e8a7d3ae49277f1	CASE-bbf115bd66a24150	simulated_execution_only	executed_simulated	l1-analyst-01	{"current": {"action_id": "ACT-9e8a7d3ae49277f1", "action_type": "simulate_user_disable", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-bbf115bd66a24150", "created_at": "2026-06-27T16:45:01.321030+00:00", "description": "Response action requested from Response Governance.", "executed_at": "2026-06-27T16:47:29.740489+00:00", "playbook_id": "PBK-DISABLE-USER-SIM", "requested_by": "l1-analyst-01", "status": "executed_simulated", "title": "Governed response: Simulated User Disable", "updated_at": "2026-06-27T16:47:29.740489+00:00"}, "previous": {"action_id": "ACT-9e8a7d3ae49277f1", "action_type": "simulate_user_disable", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-bbf115bd66a24150", "created_at": "2026-06-27T16:45:01.321030+00:00", "description": "Response action requested from Response Governance.", "executed_at": null, "playbook_id": "PBK-DISABLE-USER-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Governed response: Simulated User Disable", "updated_at": "2026-06-27T16:46:42.885196+00:00"}, "simulated_result": {"action_type": "simulate_user_disable", "execution_mode": "simulated", "result": "success", "safety_control": "No real endpoint, firewall, identity, or network control was modified."}}	2026-06-27 16:47:29.770421+00
GOV-204a79fb5cb136a6	ACT-020c2e0afd880124	CASE-e3b9092865d084ee	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-e3b9092865d084ee", "created_at": "2026-06-27T17:11:14.505861+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-2EE1EDE8", "status": "open", "title": "Investigation for RXDR-ALERT-2EE1EDE8", "updated_at": "2026-06-27T17:11:14.505861+00:00", "version": 1}, "playbook": {"action_type": "simulate_ip_block", "approval_required": true, "description": "Simulates a firewall/IP block request and execution without changing network controls.", "name": "Simulated IP Block", "playbook_id": "PBK-BLOCK-IP-SIM", "risk_level": "medium"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-27 17:12:09.497897+00
GOV-5b1238c29b5aeef7	ACT-b7f305c0a789f3dd	CASE-4116adab30eacb18	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-4116adab30eacb18", "created_at": "2026-06-27T18:15:38.761368+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-2A3CE315", "status": "open", "title": "Investigation for RXDR-ALERT-2A3CE315", "updated_at": "2026-06-27T18:15:38.761368+00:00", "version": 1}, "playbook": {"action_type": "simulate_host_isolation", "approval_required": true, "description": "Simulates endpoint isolation approval and execution without touching a real host.", "name": "Simulated Host Isolation", "playbook_id": "PBK-CONTAIN-HOST-SIM", "risk_level": "high"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-27 18:33:39.706037+00
GOV-68c340d6f2259974	ACT-b7f305c0a789f3dd	CASE-4116adab30eacb18	human_approval_decision	approved	soc-lead-01	{"approval_id": "APR-e23261c920e6ac74", "current": {"action_id": "ACT-b7f305c0a789f3dd", "action_type": "simulate_host_isolation", "approval_status": "approved", "approved_by": "soc-lead-01", "case_id": "CASE-4116adab30eacb18", "created_at": "2026-06-27T18:33:39.669761+00:00", "description": "Validate SOC Lead approval actor.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "approved", "title": "Workflow polish actor validation", "updated_at": "2026-06-27T18:33:39.836341+00:00"}, "previous": {"action_id": "ACT-b7f305c0a789f3dd", "action_type": "simulate_host_isolation", "approval_status": "pending", "approved_by": null, "case_id": "CASE-4116adab30eacb18", "created_at": "2026-06-27T18:33:39.669761+00:00", "description": "Validate SOC Lead approval actor.", "executed_at": null, "playbook_id": "PBK-CONTAIN-HOST-SIM", "requested_by": "l1-analyst-01", "status": "pending_approval", "title": "Workflow polish actor validation", "updated_at": "2026-06-27T18:33:39.669761+00:00"}, "reason": "Validate SOC Lead governance actor."}	2026-06-27 18:33:39.881351+00
GOV-cdb7caa22241e384	ACT-45d3d76b156caa6e	CASE-1ca901663c754e5c	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l2-analyst-01", "case_id": "CASE-1ca901663c754e5c", "created_at": "2026-06-29T11:40:00.144822+00:00", "priority": "P2", "severity": "high", "source_alert_id": "RXDR-ALERT-78562448", "status": "returned_to_investigation", "title": "Investigation for RXDR-ALERT-78562448", "updated_at": "2026-06-29T17:57:44.457703+00:00", "version": 3}, "playbook": {"action_type": "simulate_ip_block", "approval_required": true, "description": "Simulates a firewall/IP block request and execution without changing network controls.", "name": "Simulated IP Block", "playbook_id": "PBK-BLOCK-IP-SIM", "risk_level": "medium"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-30 04:22:05.719269+00
GOV-cb11521b02eaa74a	ACT-767220dd33ad3c31	CASE-af63d08ff99d85c1	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-af63d08ff99d85c1", "created_at": "2026-06-30T05:32:35.919059+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-3FC662C4", "status": "open", "title": "Investigation for RXDR-ALERT-3FC662C4", "updated_at": "2026-06-30T05:32:35.919059+00:00", "version": 1}, "playbook": {"action_type": "simulate_ip_block", "approval_required": true, "description": "Simulates a firewall/IP block request and execution without changing network controls.", "name": "Simulated IP Block", "playbook_id": "PBK-BLOCK-IP-SIM", "risk_level": "medium"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-30 05:35:05.679756+00
GOV-e077e312e809cb6d	ACT-745499a36ddef413	CASE-1a668b3f590a4c43	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-1a668b3f590a4c43", "created_at": "2026-06-30T06:19:12.227778+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-33E91FE6", "status": "open", "title": "Safe regression case for RXDR-ALERT-33E91FE6", "updated_at": "2026-06-30T06:19:12.227778+00:00", "version": 1}, "playbook": {"action_type": "simulate_ip_block", "approval_required": true, "description": "Simulates a firewall/IP block request and execution without changing network controls.", "name": "Simulated IP Block", "playbook_id": "PBK-BLOCK-IP-SIM", "risk_level": "medium"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-30 06:19:13.086383+00
GOV-e9669684c2201faf	ACT-53a9fea052c29e53	CASE-f1d78ceae7be3440	human_approval_required	pending	l1-analyst-01	{"case": {"assigned_to": "l1-analyst-01", "case_id": "CASE-f1d78ceae7be3440", "created_at": "2026-06-30T07:11:25.454850+00:00", "priority": "high", "severity": "high", "source_alert_id": "RXDR-ALERT-78562448", "status": "open", "title": "Idempotency regression case for RXDR-ALERT-78562448", "updated_at": "2026-06-30T07:11:26.321660+00:00", "version": 2}, "playbook": {"action_type": "simulate_ip_block", "approval_required": true, "description": "Simulates a firewall/IP block request and execution without changing network controls.", "name": "Simulated IP Block", "playbook_id": "PBK-BLOCK-IP-SIM", "risk_level": "medium"}, "policy": "No destructive response is executed without explicit human approval."}	2026-06-30 07:11:27.121776+00
\.


--
-- Data for Name: soc_lead_return_notes; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.soc_lead_return_notes (note_id, alert_id, case_id, returned_to, returned_by, reason, comment, created_at) FROM stdin;
RETNOTE-85293ff750834e92	RXDR-ALERT-8D007DB8	CASE-ebbf084629a7f104	l1-analyst-01	soc-lead-01	investigation_complete	Returned by SOC Lead for more investigation.	2026-06-27 06:47:26.57523+00
RETNOTE-2796dda079e44277	RXDR-ALERT-5539E49F	CASE-49b586aa67e84d1c	l1-analyst-01	soc-lead-01	investigation_complete	Returned by SOC Lead for more investigation.	2026-06-27 13:03:46.998884+00
RETNOTE-f1e3bd47fb2f4241	RXDR-ALERT-3488BDF6	CASE-9338369e21c8b49f	l1-analyst-01	soc-lead-01	investigation_complete	Returned by SOC Lead for more investigation.	2026-06-29 05:00:04.077994+00
RETNOTE-9f6dc1cb538c4845	RXDR-ALERT-BF7584F1	CASE-06d28924c8604d81	l1-analyst-01	soc-lead-01	investigation_complete	Returned by SOC Lead for more investigation.	2026-06-29 07:27:48.970744+00
RETNOTE-b21fae8a9323496e	RXDR-ALERT-BDA5CBAD	CASE-4d0788b844a841d2	l1-analyst-01	soc-lead-01	investigation_complete	Returned by SOC Lead for more investigation.	2026-06-29 07:28:28.064621+00
RETNOTE-ee4ad854cc5b4ced	RXDR-ALERT-BDA5CBAD	CASE-4d0788b844a841d2	l1-analyst-01	soc-lead-01	investigation_complete	Returned by SOC Lead for more investigation.	2026-06-29 07:28:53.471105+00
RETNOTE-f73e6a683e4843fe	RXDR-ALERT-BDA5CBAD	CASE-4d0788b844a841d2	l1-analyst-01	soc-lead-01	investigation_complete	Returned by SOC Lead for more investigation.	2026-06-29 07:29:04.051636+00
RETNOTE-77b70b966c0f4041	RXDR-ALERT-8C096827	CASE-8b6ce515e94e432f	l1-analyst-01	soc-lead-01	investigation_complete	Returned by SOC Lead for more investigation.	2026-06-29 07:29:23.299697+00
RETNOTE-b07f472e36bb4d33	RXDR-ALERT-49328BAD	CASE-bed03182dedb4874	l1-analyst-01	soc-lead-01	investigation_complete	Returned by SOC Lead for more investigation.	2026-06-29 07:29:34.944152+00
RETNOTE-096beaf030304047	RXDR-ALERT-2C6F9E74	CASE-8152bce13dd1d5da	l1-analyst-01	soc-lead-01	investigation_complete	Returned by SOC Lead for more investigation.	2026-06-29 07:29:40.594578+00
RETNOTE-1b5dda5e4f9a4508	RXDR-ALERT-2C6F9E74	CASE-8152bce13dd1d5da	l1-analyst-01	soc-lead-01	investigation_complete	Returned by SOC Lead for more investigation.	2026-06-29 07:35:16.038834+00
RETNOTE-a8b8a94d86d4466a	RXDR-ALERT-2C6F9E74	CASE-8152bce13dd1d5da	l1-analyst-01	soc-lead-01	investigation_complete	Returned by SOC Lead for more investigation.	2026-06-29 07:35:32.544743+00
\.


--
-- Data for Name: soc_lead_reviews; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.soc_lead_reviews (review_id, alert_id, case_id, rule_id, review_type, requested_by, reviewed_by, review_status, decision, label, reason, comment, created_at, updated_at) FROM stdin;
REV-8d59d0d9d63a4bb8	RXDR-ALERT-C1881745	CASE-b340ee05ba314e62	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 07:39:50.865228+00	2026-06-30 07:40:00.307061+00
REV-214ee8ec0d964963	RXDR-ALERT-4E290270	CASE-71bcdca38d3241bf	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 07:48:05.411655+00	2026-06-30 07:49:27.932479+00
REV-86f32cc7949d4e31	RXDR-ALERT-E1AD328D	CASE-3b4c2366a6fe43f8	RXDR-RULE-0001	closure	l2-analyst-01	\N	pending_review	closure_requested	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 09:39:14.652002+00	2026-06-30 09:39:14.885379+00
REV-e814134cbf484ade	RXDR-ALERT-3D985D69	\N	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 10:00:36.461444+00	2026-06-30 10:00:48.197392+00
REV-6a630c3e88b14d30	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	validated_true_positive	SOC lead approved closure as true positive.	2026-06-24 06:02:07.051709+00	2026-06-26 12:13:14.347812+00
REV-fdf4d07fa7cc4008	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	validated_true_positive	SOC lead approved closure as true positive.	2026-06-24 06:03:06.246107+00	2026-06-26 12:13:14.347812+00
REV-98bfc4b6478f48db	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	closure	analyst	soc-lead-01	approved	closure_approved	true_positive	validated_true_positive	SOC Lead approved closure as true positive.	2026-06-25 18:28:40.862834+00	2026-06-26 12:13:14.347812+00
REV-2f8bfc6a39e94cbf	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-26 05:36:18.436917+00	2026-06-26 12:13:14.347812+00
REV-3fcd40006aac4307	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	closure	analyst	soc-lead-01	approved	closure_approved	true_positive	validated_true_positive	SOC Lead approved closure as true positive after reviewing linked case evidence.	2026-06-26 12:13:16.979745+00	2026-06-26 12:13:17.273361+00
REV-132998439913497a	RXDR-ALERT-4AADA233	CASE-43e4148cbe6f4004	RXDR-RULE-0001	false_positive	l1-analyst-01	soc-lead-01	approved	false_positive_approved	false_positive	authorized_activity	SOC lead approved false positive and queued label for ML feedback.	2026-06-24 06:02:07.789687+00	2026-06-26 12:18:37.680629+00
REV-8ddedb04d6d547d3	RXDR-ALERT-4AADA233	CASE-43e4148cbe6f4004	RXDR-RULE-0001	false_positive	l1-analyst-01	soc-lead-01	approved	false_positive_approved	false_positive	authorized_activity	SOC lead approved false positive and queued label for ML feedback.	2026-06-24 06:03:07.953762+00	2026-06-26 12:18:37.680629+00
REV-16f034e07f2143ed	RXDR-ALERT-4AADA233	CASE-43e4148cbe6f4004	RXDR-RULE-0001	false_positive	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-26 05:36:21.635956+00	2026-06-26 12:18:37.680629+00
REV-5b04005a66704628	RXDR-ALERT-4AADA233	CASE-43e4148cbe6f4004	RXDR-RULE-0001	closure	analyst	soc-lead-01	approved	closure_approved	true_positive	validated_true_positive	SOC Lead approved closure as true positive after reviewing linked case evidence.	2026-06-26 12:18:41.460738+00	2026-06-26 12:18:41.806124+00
REV-f0283507c52c4a39	RXDR-ALERT-D0428198	CASE-85f61a6b262948cd	RXDR-RULE-0001	closure	analyst	soc-lead-01	approved	closure_approved	true_positive	validated_true_positive	SOC Lead approved closure as true positive after reviewing linked case evidence.	2026-06-27 06:30:37.546594+00	2026-06-27 06:30:37.828406+00
REV-30c36a47073a448c	RXDR-ALERT-8D007DB8	CASE-ebbf084629a7f104	RXDR-RULE-0001	false_positive	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-27 06:47:25.525095+00	2026-06-27 06:47:25.763124+00
REV-6b85de0c32b54d08	RXDR-ALERT-5539E49F	CASE-49b586aa67e84d1c	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-27 13:03:45.726757+00	2026-06-27 13:03:45.964965+00
REV-d98f86d664784777	RXDR-ALERT-E9BCD8A7	CASE-bbf115bd66a24150	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	SOC Lead approved closure.	2026-06-27 16:40:08.523725+00	2026-06-27 16:40:08.797602+00
REV-04c8a5c2fdd54213	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	Analyst completed investigation and requests SOC lead closure review.	2026-06-24 06:02:05.868485+00	2026-06-29 07:56:53.912795+00
REV-5a20eaec5a3c4074	RXDR-ALERT-2EE1EDE8	CASE-e3b9092865d084ee	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	SOC Lead approved closure.	2026-06-27 17:51:44.708898+00	2026-06-27 17:51:44.979379+00
REV-9f86c0e87e774d71	RXDR-ALERT-EEA54797	CASE-752f3f2660204ebf	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 07:42:22.986519+00	2026-06-30 07:42:32.537509+00
REV-c43f79ce4fb24766	RXDR-ALERT-6E0909F1	CASE-0c81e87053e14563	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	fix20a_direct_backend_test	Direct backend return-to-analyst test	2026-06-28 03:15:57.94282+00	2026-06-29 08:09:36.916848+00
REV-488069f50bfb4e32	RXDR-ALERT-2A3CE315	CASE-5fc18944cc144b09	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	good work	2026-06-27 18:14:18.38538+00	2026-06-27 18:14:18.685384+00
REV-f429b8d6d09247a5	RXDR-ALERT-DFFC7C47	CASE-835d1556dcd74173	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 08:30:20.919725+00	2026-06-30 08:30:44.020071+00
REV-6791611754814ed5	RXDR-ALERT-AAE3539E	CASE-dcd156dcb1024f08	RXDR-RULE-0001	closure	l1-analyst-01	\N	pending_review	closure_requested	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 09:40:50.327539+00	2026-06-30 09:40:50.557694+00
REV-bbf6924585f94919	RXDR-ALERT-3FC662C4	\N	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 11:44:21.027498+00	2026-06-30 18:03:27.189602+00
REV-9b6f8696b2064744	RXDR-ALERT-2FC9089C	CASE-ea6fe164117f4504	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	fix20a2_direct_backend_test	JSON-safe backend return test	2026-06-27 18:54:12.641399+00	2026-06-29 08:11:50.521939+00
REV-4d43c3b8c6fd4e07	RXDR-ALERT-1131FDCF	CASE-a4d1470545504046	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	cors_probe	cors probe	2026-06-27 18:35:58.3048+00	2026-06-29 09:26:13.503405+00
REV-e90b6e4382de489a	RXDR-ALERT-B18DB35D	CASE-a087cefc270fad67	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-27 17:59:53.635189+00	2026-06-29 11:30:14.713047+00
REV-426de7763b784230	RXDR-ALERT-3488BDF6	CASE-9338369e21c8b49f	RXDR-RULE-0001	false_positive	l1-analyst-01	soc-lead-01	approved	false_positive_approved	false_positive	authorized_activity	SOC Lead approved false positive.	2026-06-28 17:14:30.300349+00	2026-06-28 17:14:30.624892+00
REV-58fe6d1702ff44f8	RXDR-ALERT-8447B355	CASE-66db3b649c014e7b	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	SOC Lead approved closure.	2026-06-28 17:36:52.123161+00	2026-06-28 17:36:52.456184+00
REV-3b3864fcc6bf4300	RXDR-ALERT-BDA5CBAD	CASE-4d0788b844a841d2	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	SOC Lead approved closure.	2026-06-28 17:47:38.740394+00	2026-06-28 17:47:39.013048+00
REV-f5afb56094cb4408	RXDR-ALERT-BF7584F1	CASE-06d28924c8604d81	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	SOC Lead approved closure.	2026-06-28 17:49:34.419647+00	2026-06-28 17:49:34.695618+00
REV-8ef9882e73044a4d	RXDR-ALERT-CF49F6A0	CASE-6abec29366f543fc	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	SOC Lead approved closure.	2026-06-28 17:50:00.065242+00	2026-06-28 17:50:00.345032+00
REV-9028f78ad7104272	RXDR-ALERT-90C20A8C	CASE-4247daea5f574f56	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	SOC Lead approved closure.	2026-06-29 04:54:32.905737+00	2026-06-29 04:54:33.185776+00
REV-339dca16605c46e5	RXDR-ALERT-27BE618D	CASE-481c81c4d058482a	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	SOC Lead approved closure.	2026-06-29 04:55:19.392126+00	2026-06-29 04:55:19.668209+00
REV-33d72745725a46f6	RXDR-ALERT-3488BDF6	CASE-9338369e21c8b49f	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-29 05:00:03.019436+00	2026-06-29 05:00:03.259412+00
REV-3a3ba44ba02a4556	RXDR-ALERT-BF7584F1	CASE-06d28924c8604d81	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-29 07:27:47.890167+00	2026-06-29 07:27:48.126923+00
REV-52d4cca14aca49da	RXDR-ALERT-BDA5CBAD	CASE-4d0788b844a841d2	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-29 07:28:27.025724+00	2026-06-29 07:28:27.260241+00
REV-e202bf8c06f6495d	RXDR-ALERT-2A3CE315	CASE-5fc18944cc144b09	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	so easy ressolved 	2026-06-27 18:02:50.285103+00	2026-06-29 07:56:53.912795+00
REV-3c7ef40dbb0148ae	RXDR-ALERT-BDA5CBAD	CASE-4d0788b844a841d2	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-29 07:28:52.428028+00	2026-06-29 07:28:52.661663+00
REV-0c2118aa77b441f8	RXDR-ALERT-BDA5CBAD	CASE-4d0788b844a841d2	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-29 07:29:03.014048+00	2026-06-29 07:29:03.242097+00
REV-35376bbbd14b4cb4	RXDR-ALERT-8C096827	CASE-8b6ce515e94e432f	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-29 07:29:22.104305+00	2026-06-29 07:29:22.38676+00
REV-2e09ae115eb44dec	RXDR-ALERT-49328BAD	CASE-bed03182dedb4874	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-29 07:29:33.705445+00	2026-06-29 07:29:33.995198+00
REV-bcebb4927c834861	RXDR-ALERT-2C6F9E74	CASE-8152bce13dd1d5da	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-29 07:29:39.359708+00	2026-06-29 07:29:39.597119+00
REV-a1ae909899164af8	RXDR-ALERT-2C6F9E74	CASE-8152bce13dd1d5da	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-29 07:35:14.968441+00	2026-06-29 07:35:15.218292+00
REV-0674ad78d1164a19	RXDR-ALERT-2C6F9E74	CASE-8152bce13dd1d5da	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	needs_more_investigation	investigation_complete	Returned to analyst for more investigation.	2026-06-29 07:35:31.447388+00	2026-06-29 07:35:31.690372+00
REV-93d74fff0f4b41dd	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	Analyst completed investigation and requests SOC lead closure review.	2026-06-24 06:03:05.930895+00	2026-06-29 07:56:53.912795+00
REV-ba460273e3594101	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	L2 investigation completed. Submitting to SOC Lead for approval.	2026-06-25 18:28:40.48091+00	2026-06-29 07:56:53.912795+00
REV-c600fd68f951436f	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-25 18:56:48.838032+00	2026-06-29 07:56:53.912795+00
REV-c7ec3d4ca2f94d0d	RXDR-ALERT-40713796	CASE-edebf464786b49f1	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	L1 investigation completed. Submitting to SOC Lead with baseline evidence.	2026-06-26 12:13:14.098307+00	2026-06-29 07:56:53.912795+00
REV-9ab6706f78184739	RXDR-ALERT-4AADA233	CASE-43e4148cbe6f4004	RXDR-RULE-0001	false_positive	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	false_positive_candidate	authorized_activity	Analyst believes this alert is expected authorized activity.	2026-06-24 06:02:07.581836+00	2026-06-29 07:56:53.912795+00
REV-ac862f0b101b45a6	RXDR-ALERT-4AADA233	CASE-43e4148cbe6f4004	RXDR-RULE-0001	false_positive	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	false_positive_candidate	authorized_activity	Analyst believes this alert is expected authorized activity.	2026-06-24 06:03:07.355745+00	2026-06-29 07:56:53.912795+00
REV-bfa7ece9b94c42fc	RXDR-ALERT-4AADA233	CASE-43e4148cbe6f4004	RXDR-RULE-0001	false_positive	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	false_positive_candidate	authorized_activity	Submitted as false positive candidate.	2026-06-25 18:59:30.506647+00	2026-06-29 07:56:53.912795+00
REV-3b12747255dd4e7c	RXDR-ALERT-4AADA233	CASE-43e4148cbe6f4004	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	L1 investigation completed. Submitting to SOC Lead with baseline evidence.	2026-06-26 12:18:37.431528+00	2026-06-29 07:56:53.912795+00
REV-adf8a35459cf4c11	RXDR-ALERT-D0428198	CASE-85f61a6b262948cd	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	L1 investigation completed. Submitting to SOC Lead with baseline evidence.	2026-06-27 06:30:33.315861+00	2026-06-29 07:56:53.912795+00
REV-e238d15ffa224dbd	RXDR-ALERT-8D007DB8	CASE-ebbf084629a7f104	RXDR-RULE-0001	false_positive	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	false_positive_candidate	authorized_activity	Submitted as false positive candidate.	2026-06-27 06:46:59.148682+00	2026-06-29 07:56:53.912795+00
REV-4203b41b3b984c11	RXDR-ALERT-5539E49F	CASE-49b586aa67e84d1c	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-26 05:36:44.804328+00	2026-06-29 07:56:53.912795+00
REV-2b5861ffc07041ed	RXDR-ALERT-E9BCD8A7	CASE-bbf115bd66a24150	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	this is ressolved and checked 	2026-06-27 16:39:55.291845+00	2026-06-29 07:56:53.912795+00
REV-cd95bffd89794761	RXDR-ALERT-03E12F36	CASE-871826f1d7a74491	RXDR-RULE-0001	false_positive	l2-analyst-01	soc-lead-01	approved	false_positive_approved	false_positive	authorized_activity	Submitted as false positive candidate.	2026-06-30 08:36:40.209315+00	2026-06-30 08:36:47.134708+00
REV-5f71a683dec34b78	RXDR-ALERT-CF49F6A0	CASE-6abec29366f543fc	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	reopened	reopen_requested	reopened_investigation	investigation_complete	Submitted for SOC Lead closure review.	2026-06-28 03:19:29.707614+00	2026-06-29 09:11:39.718622+00
REV-aea67ec0e5664ab7	RXDR-ALERT-2EE1EDE8	CASE-e3b9092865d084ee	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	reopened	reopen_requested	reopened_investigation	investigation_complete	Submitted for SOC Lead closure review.	2026-06-27 17:51:38.33207+00	2026-06-29 09:11:44.143513+00
REV-b7898372d8cd4764	RXDR-ALERT-EEA54797	CASE-752f3f2660204ebf	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 07:42:43.597976+00	2026-06-30 07:43:02.297852+00
REV-2468a19910c04588	RXDR-ALERT-87E92C5B	\N	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 09:50:33.029666+00	2026-06-30 09:50:43.001515+00
REV-2b77ac0ac99c475c	RXDR-ALERT-2C6F9E74	CASE-709c6ce3a897430e	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	it is ressolved 	2026-06-28 04:23:59.604554+00	2026-06-29 07:56:53.912795+00
REV-40b749520e9e4225	RXDR-ALERT-BDA5CBAD	CASE-4d0788b844a841d2	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	it is ressolved by l2	2026-06-28 04:33:45.333347+00	2026-06-29 07:56:53.912795+00
REV-79f5bdebdfe44c76	RXDR-ALERT-8447B355	CASE-66db3b649c014e7b	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-28 09:26:00.321768+00	2026-06-29 07:56:53.912795+00
REV-5f8064b5dfb14010	RXDR-ALERT-3488BDF6	CASE-9338369e21c8b49f	RXDR-RULE-0001	false_positive	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	false_positive_candidate	authorized_activity	Submitted as false positive candidate.	2026-06-28 10:30:05.377969+00	2026-06-29 07:56:53.912795+00
REV-6541d8bdfc44493d	RXDR-ALERT-BF7584F1	CASE-06d28924c8604d81	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-28 17:49:23.098667+00	2026-06-29 07:56:53.912795+00
REV-d659fc3d36324853	RXDR-ALERT-90C20A8C	CASE-4247daea5f574f56	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 04:54:03.287363+00	2026-06-29 07:56:53.912795+00
REV-04288ee4bc6c43c2	RXDR-ALERT-3488BDF6	CASE-9338369e21c8b49f	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 04:55:59.835641+00	2026-06-29 07:56:53.912795+00
REV-2319193a03d04e56	RXDR-ALERT-49328BAD	CASE-bed03182dedb4874	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 04:56:19.442087+00	2026-06-29 07:56:53.912795+00
REV-225d3e19abee45eb	RXDR-ALERT-8C096827	CASE-8b6ce515e94e432f	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	superseded	superseded_by_later_lead_decision	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 05:01:27.576021+00	2026-06-29 07:56:53.912795+00
REV-bf9b4c7710e84f9f	RXDR-ALERT-27BE618D	CASE-481c81c4d058482a	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	reopened	reopen_requested	reopened_investigation	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 04:55:10.68408+00	2026-06-29 09:11:24.838738+00
REV-125134a8787d46f9	RXDR-ALERT-33E91FE6	CASE-ae8b6b1f254d4596	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 11:31:15.302453+00	2026-06-29 11:31:28.678755+00
REV-f4a0217cf3d542b5	RXDR-ALERT-78562448	CASE-1ca901663c754e5c	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 11:39:59.905256+00	2026-06-29 11:40:18.74038+00
REV-0864568cf3724887	RXDR-ALERT-2C6F9E74	CASE-8152bce13dd1d5da	RXDR-RULE-0001	false_positive	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	false_positive_candidate	investigation_complete	Submitted as false positive candidate.	2026-06-29 11:33:18.550668+00	2026-06-29 11:33:39.938428+00
REV-6cbb91eac4c442bc	RXDR-ALERT-2C6F9E74	CASE-8152bce13dd1d5da	RXDR-RULE-0001	false_positive	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	false_positive_candidate	investigation_complete	Submitted as false positive candidate.	2026-06-29 11:34:46.453614+00	2026-06-29 11:35:04.893162+00
REV-2d22010989814691	RXDR-ALERT-BF7584F1	CASE-06d28924c8604d81	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 17:59:19.296557+00	2026-06-29 17:59:31.426371+00
REV-abd848487eb64e8e	RXDR-ALERT-2C6F9E74	CASE-8152bce13dd1d5da	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 11:35:56.015336+00	2026-06-29 11:36:18.507452+00
REV-6367b3cac1b34f7a	RXDR-ALERT-1C07BA23	CASE-f7b733acf03f4878	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 12:18:52.880472+00	2026-06-29 12:19:01.207741+00
REV-51026806ba8e4553	RXDR-ALERT-F7EA3EED	CASE-b0422e82f7004b13	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 11:37:00.049704+00	2026-06-29 11:37:06.091411+00
REV-01d4bee205654699	RXDR-ALERT-A84354E1	CASE-2a37d22752c745dd	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 12:19:42.237461+00	2026-06-29 12:19:49.102826+00
REV-57345e197e054fad	RXDR-ALERT-3488BDF6	CASE-9338369e21c8b49f	RXDR-RULE-0001	closure	l1-analyst-01	\N	pending_review	closure_requested	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 17:58:47.687252+00	2026-06-29 17:58:47.914974+00
REV-98d77ce77190430b	RXDR-ALERT-1C07BA23	CASE-f7b733acf03f4878	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 18:00:42.440696+00	2026-06-29 18:00:57.814945+00
REV-02d00f1749424ca4	RXDR-ALERT-A46B8554	CASE-248d5f3e462f465e	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 17:59:59.835629+00	2026-06-29 18:00:13.86495+00
REV-a8bde2614afd4e95	RXDR-ALERT-14ED39AC	CASE-6ab58c91f8024215	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 18:09:05.144946+00	2026-06-29 18:09:11.941119+00
REV-217ac1679c8b47af	RXDR-ALERT-739781E5	CASE-4e8e5890ebd14adc	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	api_trace_lead_return	API trace: L2 submit for SOC Lead review	2026-06-29 18:11:33.554971+00	2026-06-29 18:11:34.979108+00
REV-c2d30b6a1cb945e3	RXDR-ALERT-739781E5	CASE-4e8e5890ebd14adc	RXDR-RULE-0001	false_positive	l2-analyst-01	soc-lead-01	rejected	returned_to_investigation	false_positive_candidate	investigation_complete	Submitted as false positive candidate.	2026-06-29 18:18:13.869456+00	2026-06-29 18:18:33.948364+00
REV-e1e8a72338f84f8b	RXDR-ALERT-739781E5	CASE-4e8e5890ebd14adc	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-29 18:18:47.567912+00	2026-06-29 18:18:59.764259+00
REV-cd96563c0d354279	RXDR-ALERT-4BBA1D82	CASE-82aeddaece4a4401	RXDR-RULE-0001	closure	l1-analyst-01	\N	pending_review	closure_requested	true_positive_candidate	investigation_complete	it is ressolved by sanalyst 1 testing	2026-06-30 04:44:28.332598+00	2026-06-30 04:44:28.567591+00
REV-0db08d2400ef412f	RXDR-ALERT-CAC5C89A	CASE-55ddb3c0986d44ca	RXDR-RULE-0001	closure	l1-analyst-01	\N	pending_review	closure_requested	true_positive_candidate	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 04:45:45.344622+00	2026-06-30 04:45:45.575038+00
REV-8c0746fdc5734b61	RXDR-ALERT-D7205A0F	CASE-bded2df93ac842e0	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 07:38:50.120513+00	2026-06-30 07:39:04.136823+00
REV-beaffec5132c46db	RXDR-ALERT-1BE1948A	CASE-2763a82f1e8c4039	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 07:45:22.475069+00	2026-06-30 07:45:34.034198+00
REV-e567af7a2ac74bc5	RXDR-ALERT-BF7584F1	CASE-06d28924c8604d81	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	regression_l1_return	safe regression L1 submit	2026-06-30 06:19:04.860029+00	2026-06-30 06:19:06.900989+00
REV-181d891383644bea	RXDR-ALERT-F47A0025	CASE-2177f1aa09c74efa	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 09:33:37.987653+00	2026-06-30 09:34:05.218015+00
REV-3d20d201164e491f	RXDR-ALERT-2651F85B	\N	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 09:58:08.500001+00	2026-06-30 09:58:13.149476+00
REV-f4a7b776486c4c5e	RXDR-ALERT-33E91FE6	CASE-ae8b6b1f254d4596	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	regression_l2_return	safe regression L2 submit	2026-06-30 06:19:08.401427+00	2026-06-30 06:19:10.428181+00
REV-7f0cf49119cf4252	RXDR-ALERT-BF7584F1	CASE-06d28924c8604d81	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	regression_l1_return	full regression L1 submit	2026-06-30 07:11:18.008478+00	2026-06-30 07:11:20.120949+00
REV-0218162b33f04648	RXDR-ALERT-78562448	CASE-1ca901663c754e5c	RXDR-RULE-0001	closure	l2-analyst-01	soc-lead-01	rejected	returned_to_investigation	true_positive_candidate	regression_l2_return	full regression L2 submit	2026-06-30 07:11:21.627584+00	2026-06-30 07:11:23.651379+00
REV-4c789b79532145aa	RXDR-ALERT-6FDCFCBA	CASE-ff8a2f4c7cbb450d	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 04:46:15.708123+00	2026-06-30 07:26:08.423205+00
REV-c296033d83ab45c2	RXDR-ALERT-BF7584F1	CASE-06d28924c8604d81	RXDR-RULE-0001	closure	l1-analyst-01	soc-lead-01	approved	closure_approved	true_positive	investigation_complete	Submitted for SOC Lead closure review.	2026-06-30 07:38:21.884017+00	2026-06-30 07:38:29.215947+00
\.


--
-- Data for Name: suppression_candidates; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.suppression_candidates (candidate_id, alert_id, rule_id, reason, proposed_by, approved_by, status, created_at) FROM stdin;
SUPC-c5ac6a2dfa464e8a	RXDR-ALERT-4AADA233	RXDR-RULE-0001	authorized_activity	l1-analyst-01	soc-lead-01	approved_candidate	2026-06-24 06:02:09.040686+00
SUPC-859219ed978949bb	RXDR-ALERT-4AADA233	RXDR-RULE-0001	authorized_activity	l1-analyst-01	soc-lead-01	approved_candidate	2026-06-24 06:03:09.362852+00
SUPC-d1a01d5838cb48b7	RXDR-ALERT-3488BDF6	RXDR-RULE-0001	authorized_activity	l1-analyst-01	soc-lead-01	approved_candidate	2026-06-28 17:14:30.390127+00
SUPC-e68d5eae7a39424c	RXDR-ALERT-03E12F36	RXDR-RULE-0001	authorized_activity	l2-analyst-01	soc-lead-01	approved_candidate	2026-06-30 08:36:47.134708+00
\.


--
-- Data for Name: suppression_rules; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.suppression_rules (suppression_id, scope, criteria, active, hit_count, last_hit_at, expires_at, created_at) FROM stdin;
SUP-phase11-demo-noise	demo-noise-control	{"reason": "Suppress repeated demo replay noise only; never suppress production telemetry.", "demo_run_id_prefix": "phase10-"}	t	0	\N	\N	2026-06-22 09:28:06.148859+00
\.


--
-- Data for Name: tuning_recommendations; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.tuning_recommendations (recommendation_id, rule_id, reason, patch_path, created_at) FROM stdin;
TUNE-phase11-bruteforce-window	RXDR-RULE-0001	Phase 11 tuning: brute-force rule should explicitly track failed-login threshold, successful-login follow-up, and source-IP reputation before raising high-severity alert.	generated/rule-tuning/phase11-tuning-export.json	2026-06-22 09:28:06.143651+00
\.


--
-- Data for Name: workflow_notes; Type: TABLE DATA; Schema: public; Owner: raqeeb
--

COPY public.workflow_notes (note_id, target_id, author, note, created_at) FROM stdin;
NOTE-6f13c54957e0cbc5	RXDR-ALERT-DD16171A	l1-analyst-01	Phase 6 validation note: analyst started investigation.	2026-06-20 19:18:02.862008+00
NOTE-fd944235c02f2098	CASE-67f09f7b25d13efc	l2-analyst-01	Phase 7 validation note: evidence collection started.	2026-06-21 04:30:12.666465+00
NOTE-914dd467129717cc	RXDR-ALERT-3D59C194	phase12-dashboard-validation	phase12-core-dashboard-validation-20260623T050538Z dashboard SOC workflow validation note	2026-06-23 05:05:39.149365+00
NOTE-730824c7e121a4a7	CASE-67f09f7b25d13efc	phase12-dashboard-validation	phase12-core-dashboard-validation-20260623T050538Z dashboard case note validation	2026-06-23 05:05:39.454625+00
NOTE-a3d764e119bfb441	RXDR-ALERT-AA963AAA	l1-analyst-01	this is a test alert data	2026-06-23 06:41:05.204778+00
NOTE-532cbd43bea7d0a8	RXDR-ALERT-BF761B85	system	Flight 1 guided SOC validation: alert assigned and moved to investigating.	2026-06-23 07:54:06.323753+00
NOTE-0b27a0af2b68d1b3	RXDR-ALERT-8D007DB8	l1-analyst-01	this is the test data	2026-06-23 09:30:01.172032+00
NOTE-e8795c45196958b8	CASE-ebbf084629a7f104	l1-analyst-01	test case note	2026-06-23 09:38:00.301824+00
NOTE-bbba421bf1dd63bb	RXDR-ALERT-8D007DB8	l2-analyst-01	note	2026-06-23 09:59:54.232389+00
NOTE-f40a2d4e7b333fae	RXDR-ALERT-BF761B85	l1-analyst-01	hello testing 123	2026-06-23 13:20:19.106631+00
NOTE-d49e49ee98a13c50	RXDR-ALERT-BF761B85	l1-analyst-01	hello testing 123	2026-06-23 13:20:34.494813+00
NOTE-08b7dd8bd1fa8bef	RXDR-ALERT-AA963AAA	l1-analyst-01	hello testing 123	2026-06-23 13:28:12.061819+00
NOTE-e230d337f72444fd	RXDR-ALERT-8D007DB8	l1-analyst-01	hello testing 123	2026-06-23 13:32:49.588725+00
NOTE-72370246953d3179	RXDR-ALERT-413E96DC	l1-analyst-01	test	2026-06-23 17:22:55.071588+00
NOTE-d8d36606c90f6926	RXDR-ALERT-413E96DC	l1-analyst-01	test	2026-06-23 17:23:17.254604+00
NOTE-41dd2f621eee9625	RXDR-ALERT-413E96DC	l1-analyst-01	test	2026-06-23 17:24:07.276131+00
NOTE-b014f8fe304f1625	CASE-98faf84debed63f4	soc-lead-01	this is false positive	2026-06-27 07:46:47.053907+00
NOTE-0ecc2410850aeb26	CASE-af63d08ff99d85c1	l1-analyst-01	needs investigation	2026-06-30 05:33:32.224118+00
\.


--
-- Name: alert_assignments alert_assignments_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.alert_assignments
    ADD CONSTRAINT alert_assignments_pkey PRIMARY KEY (assignment_id);


--
-- Name: alert_workflow_state alert_workflow_state_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.alert_workflow_state
    ADD CONSTRAINT alert_workflow_state_pkey PRIMARY KEY (alert_id);


--
-- Name: analysts analysts_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.analysts
    ADD CONSTRAINT analysts_pkey PRIMARY KEY (analyst_id);


--
-- Name: case_alerts case_alerts_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.case_alerts
    ADD CONSTRAINT case_alerts_pkey PRIMARY KEY (case_id, alert_id);


--
-- Name: case_evidence case_evidence_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.case_evidence
    ADD CONSTRAINT case_evidence_pkey PRIMARY KEY (evidence_id);


--
-- Name: case_evidence_registry case_evidence_registry_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.case_evidence_registry
    ADD CONSTRAINT case_evidence_registry_pkey PRIMARY KEY (evidence_id);


--
-- Name: case_workflow_state case_workflow_state_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.case_workflow_state
    ADD CONSTRAINT case_workflow_state_pkey PRIMARY KEY (case_id);


--
-- Name: compliance_evaluations compliance_evaluations_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.compliance_evaluations
    ADD CONSTRAINT compliance_evaluations_pkey PRIMARY KEY (evaluation_id);


--
-- Name: lifecycle_snapshots lifecycle_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.lifecycle_snapshots
    ADD CONSTRAINT lifecycle_snapshots_pkey PRIMARY KEY (snapshot_id);


--
-- Name: ml_feedback ml_feedback_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.ml_feedback
    ADD CONSTRAINT ml_feedback_pkey PRIMARY KEY (feedback_id);


--
-- Name: ml_feedback_queue ml_feedback_queue_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.ml_feedback_queue
    ADD CONSTRAINT ml_feedback_queue_pkey PRIMARY KEY (feedback_id);


--
-- Name: ml_training_runs ml_training_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.ml_training_runs
    ADD CONSTRAINT ml_training_runs_pkey PRIMARY KEY (run_id);


--
-- Name: response_actions response_actions_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.response_actions
    ADD CONSTRAINT response_actions_pkey PRIMARY KEY (action_id);


--
-- Name: response_approvals response_approvals_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.response_approvals
    ADD CONSTRAINT response_approvals_pkey PRIMARY KEY (approval_id);


--
-- Name: response_governance response_governance_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.response_governance
    ADD CONSTRAINT response_governance_pkey PRIMARY KEY (governance_id);


--
-- Name: soc_lead_return_notes soc_lead_return_notes_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.soc_lead_return_notes
    ADD CONSTRAINT soc_lead_return_notes_pkey PRIMARY KEY (note_id);


--
-- Name: soc_lead_reviews soc_lead_reviews_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.soc_lead_reviews
    ADD CONSTRAINT soc_lead_reviews_pkey PRIMARY KEY (review_id);


--
-- Name: suppression_candidates suppression_candidates_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.suppression_candidates
    ADD CONSTRAINT suppression_candidates_pkey PRIMARY KEY (candidate_id);


--
-- Name: suppression_rules suppression_rules_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.suppression_rules
    ADD CONSTRAINT suppression_rules_pkey PRIMARY KEY (suppression_id);


--
-- Name: tuning_recommendations tuning_recommendations_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.tuning_recommendations
    ADD CONSTRAINT tuning_recommendations_pkey PRIMARY KEY (recommendation_id);


--
-- Name: workflow_notes workflow_notes_pkey; Type: CONSTRAINT; Schema: public; Owner: raqeeb
--

ALTER TABLE ONLY public.workflow_notes
    ADD CONSTRAINT workflow_notes_pkey PRIMARY KEY (note_id);


--
-- Name: idx_case_evidence_registry_alert; Type: INDEX; Schema: public; Owner: raqeeb
--

CREATE INDEX idx_case_evidence_registry_alert ON public.case_evidence_registry USING btree (alert_id);


--
-- Name: idx_case_evidence_registry_case; Type: INDEX; Schema: public; Owner: raqeeb
--

CREATE INDEX idx_case_evidence_registry_case ON public.case_evidence_registry USING btree (case_id);


--
-- Name: idx_case_workflow_state_case_status; Type: INDEX; Schema: public; Owner: raqeeb
--

CREATE INDEX idx_case_workflow_state_case_status ON public.case_workflow_state USING btree (case_status);


--
-- Name: idx_case_workflow_state_explicit_case; Type: INDEX; Schema: public; Owner: raqeeb
--

CREATE INDEX idx_case_workflow_state_explicit_case ON public.case_workflow_state USING btree (explicit_case);


--
-- Name: idx_case_workflow_state_source_explicit_case_status; Type: INDEX; Schema: public; Owner: raqeeb
--

CREATE INDEX idx_case_workflow_state_source_explicit_case_status ON public.case_workflow_state USING btree (source_alert_id, explicit_case, case_status);


--
-- Name: idx_ml_feedback_queue_alert; Type: INDEX; Schema: public; Owner: raqeeb
--

CREATE INDEX idx_ml_feedback_queue_alert ON public.ml_feedback_queue USING btree (alert_id);


--
-- Name: idx_ml_feedback_queue_label; Type: INDEX; Schema: public; Owner: raqeeb
--

CREATE INDEX idx_ml_feedback_queue_label ON public.ml_feedback_queue USING btree (analyst_label);


--
-- Name: idx_soc_lead_return_notes_alert; Type: INDEX; Schema: public; Owner: raqeeb
--

CREATE INDEX idx_soc_lead_return_notes_alert ON public.soc_lead_return_notes USING btree (alert_id);


--
-- Name: idx_soc_lead_reviews_alert; Type: INDEX; Schema: public; Owner: raqeeb
--

CREATE INDEX idx_soc_lead_reviews_alert ON public.soc_lead_reviews USING btree (alert_id);


--
-- Name: idx_soc_lead_reviews_type_status; Type: INDEX; Schema: public; Owner: raqeeb
--

CREATE INDEX idx_soc_lead_reviews_type_status ON public.soc_lead_reviews USING btree (review_type, review_status);


--
-- Name: idx_suppression_candidates_status; Type: INDEX; Schema: public; Owner: raqeeb
--

CREATE INDEX idx_suppression_candidates_status ON public.suppression_candidates USING btree (status);


--
-- PostgreSQL database dump complete
--

\unrestrict QTVCbBEUdR7md7ag5crjNdY2HoE2eZ7gm04zJC9oo845srvRXDNaaolKdlVcGJi

