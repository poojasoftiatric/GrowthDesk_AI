--
-- PostgreSQL database dump
--

\restrict KdeUp3OxUMrN4fmBCQ9ZEeCjfUp37qFkHn7UgDlna6AbJEZaxmxIeJySLXhcoKF

-- Dumped from database version 16.16
-- Dumped by pg_dump version 16.16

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
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


ALTER TABLE public.alembic_version OWNER TO growthdesk;

--
-- Name: assistant_messages; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.assistant_messages (
    id uuid NOT NULL,
    session_id uuid NOT NULL,
    role character varying(50) NOT NULL,
    content text NOT NULL,
    tool_calls jsonb NOT NULL,
    sources jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.assistant_messages OWNER TO growthdesk;

--
-- Name: assistant_pending_actions; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.assistant_pending_actions (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    session_id uuid NOT NULL,
    message_id uuid,
    requested_by_user_id uuid,
    tool_name character varying(120) NOT NULL,
    arguments jsonb NOT NULL,
    impact_summary text NOT NULL,
    status character varying(50) NOT NULL,
    execution_result jsonb,
    expires_at timestamp with time zone NOT NULL,
    resolved_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.assistant_pending_actions OWNER TO growthdesk;

--
-- Name: assistant_sessions; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.assistant_sessions (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    user_id uuid,
    title character varying(200) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.assistant_sessions OWNER TO growthdesk;

--
-- Name: campaign_creators; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.campaign_creators (
    id uuid NOT NULL,
    campaign_id uuid NOT NULL,
    creator_id uuid NOT NULL,
    deliverable_type character varying(200) NOT NULL,
    fee numeric(10,2) NOT NULL,
    status character varying(50) NOT NULL,
    due_date date NOT NULL,
    asset_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.campaign_creators OWNER TO growthdesk;

--
-- Name: campaign_metrics; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.campaign_metrics (
    id uuid NOT NULL,
    campaign_id uuid NOT NULL,
    metric_date date NOT NULL,
    impressions integer NOT NULL,
    clicks integer NOT NULL,
    conversions integer NOT NULL,
    spend numeric(10,2) NOT NULL,
    revenue numeric(12,2) NOT NULL,
    data_origin character varying(50) NOT NULL
);


ALTER TABLE public.campaign_metrics OWNER TO growthdesk;

--
-- Name: campaigns; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.campaigns (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    name character varying(200) NOT NULL,
    objective character varying(50) NOT NULL,
    status character varying(50) NOT NULL,
    channel character varying(50) NOT NULL,
    budget numeric(12,2) NOT NULL,
    spent numeric(12,2) NOT NULL,
    target_audience text NOT NULL,
    start_date date NOT NULL,
    end_date date NOT NULL,
    kpi_target jsonb NOT NULL,
    data_origin character varying(50) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.campaigns OWNER TO growthdesk;

--
-- Name: content_revisions; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.content_revisions (
    id uuid NOT NULL,
    content_id uuid NOT NULL,
    previous_status character varying(50) NOT NULL,
    new_status character varying(50) NOT NULL,
    body_snapshot text NOT NULL,
    changed_by_user_id uuid,
    note text,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.content_revisions OWNER TO growthdesk;

--
-- Name: creators; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.creators (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    name character varying(160) NOT NULL,
    handle character varying(120) NOT NULL,
    platform character varying(50) NOT NULL,
    niche character varying(120) NOT NULL,
    followers_count integer NOT NULL,
    engagement_rate numeric(5,2) NOT NULL,
    avg_cpm numeric(10,2) NOT NULL,
    status character varying(50) NOT NULL,
    contact_email character varying(255) NOT NULL,
    notes text,
    data_origin character varying(50) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.creators OWNER TO growthdesk;

--
-- Name: generated_contents; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.generated_contents (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    campaign_id uuid,
    asset_id uuid,
    created_by_user_id uuid,
    content_type character varying(50) NOT NULL,
    platform character varying(80) NOT NULL,
    tone character varying(80) NOT NULL,
    prompt_brief text NOT NULL,
    generated_body text NOT NULL,
    used_rag_doc_ids jsonb NOT NULL,
    model_name character varying(120) NOT NULL,
    status character varying(50) NOT NULL,
    review_notes text,
    reviewed_by_user_id uuid,
    reviewed_at timestamp with time zone,
    approved_at timestamp with time zone,
    publish_target character varying(80),
    external_publish_id character varying(200),
    published_at timestamp with time zone,
    data_origin character varying(50) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.generated_contents OWNER TO growthdesk;

--
-- Name: knowledge_documents; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.knowledge_documents (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    asset_id uuid,
    created_by_user_id uuid,
    title character varying(220) NOT NULL,
    category character varying(50) NOT NULL,
    source_type character varying(50) NOT NULL,
    content_hash character varying(64) NOT NULL,
    chunk_count integer NOT NULL,
    status character varying(50) NOT NULL,
    error_message text,
    data_origin character varying(50) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.knowledge_documents OWNER TO growthdesk;

--
-- Name: media_assets; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.media_assets (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    uploaded_by_user_id uuid,
    campaign_id uuid,
    s3_bucket character varying(255) NOT NULL,
    s3_key character varying(512) NOT NULL,
    original_filename character varying(255) NOT NULL,
    content_type character varying(120) NOT NULL,
    size_bytes bigint NOT NULL,
    asset_kind character varying(50) NOT NULL,
    checksum_sha256 character varying(64),
    upload_status character varying(50) NOT NULL,
    data_origin character varying(50) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.media_assets OWNER TO growthdesk;

--
-- Name: users; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.users (
    id uuid NOT NULL,
    email character varying(255) NOT NULL,
    full_name character varying(160) NOT NULL,
    hashed_password character varying(255) NOT NULL,
    role character varying(40) NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.users OWNER TO growthdesk;

--
-- Name: workspace_members; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.workspace_members (
    id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    user_id uuid NOT NULL,
    role character varying(40) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.workspace_members OWNER TO growthdesk;

--
-- Name: workspaces; Type: TABLE; Schema: public; Owner: growthdesk
--

CREATE TABLE public.workspaces (
    id uuid NOT NULL,
    name character varying(160) NOT NULL,
    slug character varying(120) NOT NULL,
    description text,
    pinecone_namespace character varying(160) NOT NULL,
    is_demo boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.workspaces OWNER TO growthdesk;

--
-- Data for Name: alembic_version; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.alembic_version (version_num) FROM stdin;
0001_initial_schema
\.


--
-- Data for Name: assistant_messages; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.assistant_messages (id, session_id, role, content, tool_calls, sources, created_at) FROM stdin;
\.


--
-- Data for Name: assistant_pending_actions; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.assistant_pending_actions (id, workspace_id, session_id, message_id, requested_by_user_id, tool_name, arguments, impact_summary, status, execution_result, expires_at, resolved_at, created_at) FROM stdin;
\.


--
-- Data for Name: assistant_sessions; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.assistant_sessions (id, workspace_id, user_id, title, created_at, updated_at) FROM stdin;
\.


--
-- Data for Name: campaign_creators; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.campaign_creators (id, campaign_id, creator_id, deliverable_type, fee, status, due_date, asset_id, created_at) FROM stdin;
\.


--
-- Data for Name: campaign_metrics; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.campaign_metrics (id, campaign_id, metric_date, impressions, clicks, conversions, spend, revenue, data_origin) FROM stdin;
\.


--
-- Data for Name: campaigns; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.campaigns (id, workspace_id, name, objective, status, channel, budget, spent, target_audience, start_date, end_date, kpi_target, data_origin, created_at, updated_at) FROM stdin;
\.


--
-- Data for Name: content_revisions; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.content_revisions (id, content_id, previous_status, new_status, body_snapshot, changed_by_user_id, note, created_at) FROM stdin;
\.


--
-- Data for Name: creators; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.creators (id, workspace_id, name, handle, platform, niche, followers_count, engagement_rate, avg_cpm, status, contact_email, notes, data_origin, created_at, updated_at) FROM stdin;
\.


--
-- Data for Name: generated_contents; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.generated_contents (id, workspace_id, campaign_id, asset_id, created_by_user_id, content_type, platform, tone, prompt_brief, generated_body, used_rag_doc_ids, model_name, status, review_notes, reviewed_by_user_id, reviewed_at, approved_at, publish_target, external_publish_id, published_at, data_origin, created_at, updated_at) FROM stdin;
\.


--
-- Data for Name: knowledge_documents; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.knowledge_documents (id, workspace_id, asset_id, created_by_user_id, title, category, source_type, content_hash, chunk_count, status, error_message, data_origin, created_at, updated_at) FROM stdin;
\.


--
-- Data for Name: media_assets; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.media_assets (id, workspace_id, uploaded_by_user_id, campaign_id, s3_bucket, s3_key, original_filename, content_type, size_bytes, asset_kind, checksum_sha256, upload_status, data_origin, created_at, updated_at) FROM stdin;
\.


--
-- Data for Name: users; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.users (id, email, full_name, hashed_password, role, is_active, created_at, updated_at) FROM stdin;
9137471c-e192-465e-8fe7-46195bc21f47	admin@growthdesk.ai	Alex Morgan (Admin)	$2b$12$c2d6qbKwrkTBnFdOOHRsa.fTrhwq.mbi162TqVfbU9IuBzXXJgAue	admin	t	2026-12-17 10:21:56.08709+00	2026-12-17 10:21:56.08709+00
3a1d691f-4f8f-46c4-991d-473747a17928	marketer@growthdesk.ai	Maya Chen (Marketing Team)	$2b$12$PjnQ0oKY9lDhHn3Fsvp1EumILGWlkJmNAGQKZqbT9gCpAL1HwA3s.	marketing_team	t	2026-12-17 10:21:56.08709+00	2026-12-17 10:21:56.08709+00
\.


--
-- Data for Name: workspace_members; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.workspace_members (id, workspace_id, user_id, role, created_at) FROM stdin;
b3b0bb3e-1902-449a-86db-0877a7d42463	d11b470f-1258-4ed7-93fe-42b5f3ef0ddd	9137471c-e192-465e-8fe7-46195bc21f47	admin	2026-12-17 10:21:56.08709+00
079b9cc9-6e7d-4849-b4d3-2251d1945a1d	de439f1d-814d-425b-a9dd-e015228f7548	9137471c-e192-465e-8fe7-46195bc21f47	admin	2026-12-17 10:21:56.08709+00
15d48bf8-01e8-41aa-bad7-5d73bf20a22e	d11b470f-1258-4ed7-93fe-42b5f3ef0ddd	3a1d691f-4f8f-46c4-991d-473747a17928	marketing_team	2026-12-17 10:21:56.08709+00
\.


--
-- Data for Name: workspaces; Type: TABLE DATA; Schema: public; Owner: growthdesk
--

COPY public.workspaces (id, name, slug, description, pinecone_namespace, is_demo, created_at, updated_at) FROM stdin;
d11b470f-1258-4ed7-93fe-42b5f3ef0ddd	GrowthDesk Demo Workspace	growthdesk-demo	Primary workspace for exploring GrowthDesk AI demo campaigns, creators, and RAG.	ws_growthdesk_demo	t	2026-12-17 10:21:56.08709+00	2026-12-17 10:21:56.08709+00
de439f1d-814d-425b-a9dd-e015228f7548	Executive Strategy Workspace	executive-sandbox	Admin-only isolated workspace to verify workspace-level knowledge isolation.	ws_executive_strategy	t	2026-12-17 10:21:56.08709+00	2026-12-17 10:21:56.08709+00
\.


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: assistant_messages assistant_messages_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.assistant_messages
    ADD CONSTRAINT assistant_messages_pkey PRIMARY KEY (id);


--
-- Name: assistant_pending_actions assistant_pending_actions_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.assistant_pending_actions
    ADD CONSTRAINT assistant_pending_actions_pkey PRIMARY KEY (id);


--
-- Name: assistant_sessions assistant_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.assistant_sessions
    ADD CONSTRAINT assistant_sessions_pkey PRIMARY KEY (id);


--
-- Name: campaign_creators campaign_creators_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.campaign_creators
    ADD CONSTRAINT campaign_creators_pkey PRIMARY KEY (id);


--
-- Name: campaign_metrics campaign_metrics_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.campaign_metrics
    ADD CONSTRAINT campaign_metrics_pkey PRIMARY KEY (id);


--
-- Name: campaigns campaigns_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.campaigns
    ADD CONSTRAINT campaigns_pkey PRIMARY KEY (id);


--
-- Name: content_revisions content_revisions_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.content_revisions
    ADD CONSTRAINT content_revisions_pkey PRIMARY KEY (id);


--
-- Name: creators creators_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.creators
    ADD CONSTRAINT creators_pkey PRIMARY KEY (id);


--
-- Name: generated_contents generated_contents_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.generated_contents
    ADD CONSTRAINT generated_contents_pkey PRIMARY KEY (id);


--
-- Name: knowledge_documents knowledge_documents_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.knowledge_documents
    ADD CONSTRAINT knowledge_documents_pkey PRIMARY KEY (id);


--
-- Name: media_assets media_assets_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.media_assets
    ADD CONSTRAINT media_assets_pkey PRIMARY KEY (id);


--
-- Name: campaign_metrics uq_campaign_metric_date; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.campaign_metrics
    ADD CONSTRAINT uq_campaign_metric_date UNIQUE (campaign_id, metric_date);


--
-- Name: creators uq_creator_workspace_handle; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.creators
    ADD CONSTRAINT uq_creator_workspace_handle UNIQUE (workspace_id, handle);


--
-- Name: media_assets uq_media_assets_s3_key; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.media_assets
    ADD CONSTRAINT uq_media_assets_s3_key UNIQUE (s3_key);


--
-- Name: workspace_members uq_workspace_member; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.workspace_members
    ADD CONSTRAINT uq_workspace_member UNIQUE (workspace_id, user_id);


--
-- Name: workspaces uq_workspaces_pinecone_namespace; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.workspaces
    ADD CONSTRAINT uq_workspaces_pinecone_namespace UNIQUE (pinecone_namespace);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: workspace_members workspace_members_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.workspace_members
    ADD CONSTRAINT workspace_members_pkey PRIMARY KEY (id);


--
-- Name: workspaces workspaces_pkey; Type: CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.workspaces
    ADD CONSTRAINT workspaces_pkey PRIMARY KEY (id);


--
-- Name: ix_assistant_messages_session_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_assistant_messages_session_id ON public.assistant_messages USING btree (session_id);


--
-- Name: ix_assistant_pending_actions_session_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_assistant_pending_actions_session_id ON public.assistant_pending_actions USING btree (session_id);


--
-- Name: ix_assistant_pending_actions_status; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_assistant_pending_actions_status ON public.assistant_pending_actions USING btree (status);


--
-- Name: ix_assistant_pending_actions_workspace_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_assistant_pending_actions_workspace_id ON public.assistant_pending_actions USING btree (workspace_id);


--
-- Name: ix_assistant_sessions_workspace_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_assistant_sessions_workspace_id ON public.assistant_sessions USING btree (workspace_id);


--
-- Name: ix_campaign_creators_campaign_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_campaign_creators_campaign_id ON public.campaign_creators USING btree (campaign_id);


--
-- Name: ix_campaign_creators_creator_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_campaign_creators_creator_id ON public.campaign_creators USING btree (creator_id);


--
-- Name: ix_campaign_metrics_campaign_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_campaign_metrics_campaign_id ON public.campaign_metrics USING btree (campaign_id);


--
-- Name: ix_campaign_metrics_metric_date; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_campaign_metrics_metric_date ON public.campaign_metrics USING btree (metric_date);


--
-- Name: ix_campaigns_workspace_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_campaigns_workspace_id ON public.campaigns USING btree (workspace_id);


--
-- Name: ix_content_revisions_content_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_content_revisions_content_id ON public.content_revisions USING btree (content_id);


--
-- Name: ix_creators_workspace_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_creators_workspace_id ON public.creators USING btree (workspace_id);


--
-- Name: ix_generated_contents_campaign_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_generated_contents_campaign_id ON public.generated_contents USING btree (campaign_id);


--
-- Name: ix_generated_contents_content_type; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_generated_contents_content_type ON public.generated_contents USING btree (content_type);


--
-- Name: ix_generated_contents_status; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_generated_contents_status ON public.generated_contents USING btree (status);


--
-- Name: ix_generated_contents_workspace_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_generated_contents_workspace_id ON public.generated_contents USING btree (workspace_id);


--
-- Name: ix_knowledge_documents_category; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_knowledge_documents_category ON public.knowledge_documents USING btree (category);


--
-- Name: ix_knowledge_documents_content_hash; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_knowledge_documents_content_hash ON public.knowledge_documents USING btree (content_hash);


--
-- Name: ix_knowledge_documents_workspace_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_knowledge_documents_workspace_id ON public.knowledge_documents USING btree (workspace_id);


--
-- Name: ix_media_assets_asset_kind; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_media_assets_asset_kind ON public.media_assets USING btree (asset_kind);


--
-- Name: ix_media_assets_campaign_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_media_assets_campaign_id ON public.media_assets USING btree (campaign_id);


--
-- Name: ix_media_assets_workspace_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_media_assets_workspace_id ON public.media_assets USING btree (workspace_id);


--
-- Name: ix_users_email; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE UNIQUE INDEX ix_users_email ON public.users USING btree (email);


--
-- Name: ix_workspace_members_user_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_workspace_members_user_id ON public.workspace_members USING btree (user_id);


--
-- Name: ix_workspace_members_workspace_id; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE INDEX ix_workspace_members_workspace_id ON public.workspace_members USING btree (workspace_id);


--
-- Name: ix_workspaces_slug; Type: INDEX; Schema: public; Owner: growthdesk
--

CREATE UNIQUE INDEX ix_workspaces_slug ON public.workspaces USING btree (slug);


--
-- Name: assistant_messages assistant_messages_session_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.assistant_messages
    ADD CONSTRAINT assistant_messages_session_id_fkey FOREIGN KEY (session_id) REFERENCES public.assistant_sessions(id) ON DELETE CASCADE;


--
-- Name: assistant_pending_actions assistant_pending_actions_message_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.assistant_pending_actions
    ADD CONSTRAINT assistant_pending_actions_message_id_fkey FOREIGN KEY (message_id) REFERENCES public.assistant_messages(id) ON DELETE SET NULL;


--
-- Name: assistant_pending_actions assistant_pending_actions_requested_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.assistant_pending_actions
    ADD CONSTRAINT assistant_pending_actions_requested_by_user_id_fkey FOREIGN KEY (requested_by_user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: assistant_pending_actions assistant_pending_actions_session_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.assistant_pending_actions
    ADD CONSTRAINT assistant_pending_actions_session_id_fkey FOREIGN KEY (session_id) REFERENCES public.assistant_sessions(id) ON DELETE CASCADE;


--
-- Name: assistant_pending_actions assistant_pending_actions_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.assistant_pending_actions
    ADD CONSTRAINT assistant_pending_actions_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: assistant_sessions assistant_sessions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.assistant_sessions
    ADD CONSTRAINT assistant_sessions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: assistant_sessions assistant_sessions_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.assistant_sessions
    ADD CONSTRAINT assistant_sessions_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: campaign_creators campaign_creators_asset_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.campaign_creators
    ADD CONSTRAINT campaign_creators_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES public.media_assets(id) ON DELETE SET NULL;


--
-- Name: campaign_creators campaign_creators_campaign_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.campaign_creators
    ADD CONSTRAINT campaign_creators_campaign_id_fkey FOREIGN KEY (campaign_id) REFERENCES public.campaigns(id) ON DELETE CASCADE;


--
-- Name: campaign_creators campaign_creators_creator_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.campaign_creators
    ADD CONSTRAINT campaign_creators_creator_id_fkey FOREIGN KEY (creator_id) REFERENCES public.creators(id) ON DELETE CASCADE;


--
-- Name: campaign_metrics campaign_metrics_campaign_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.campaign_metrics
    ADD CONSTRAINT campaign_metrics_campaign_id_fkey FOREIGN KEY (campaign_id) REFERENCES public.campaigns(id) ON DELETE CASCADE;


--
-- Name: campaigns campaigns_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.campaigns
    ADD CONSTRAINT campaigns_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: content_revisions content_revisions_changed_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.content_revisions
    ADD CONSTRAINT content_revisions_changed_by_user_id_fkey FOREIGN KEY (changed_by_user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: content_revisions content_revisions_content_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.content_revisions
    ADD CONSTRAINT content_revisions_content_id_fkey FOREIGN KEY (content_id) REFERENCES public.generated_contents(id) ON DELETE CASCADE;


--
-- Name: creators creators_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.creators
    ADD CONSTRAINT creators_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: generated_contents generated_contents_asset_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.generated_contents
    ADD CONSTRAINT generated_contents_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES public.media_assets(id) ON DELETE SET NULL;


--
-- Name: generated_contents generated_contents_campaign_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.generated_contents
    ADD CONSTRAINT generated_contents_campaign_id_fkey FOREIGN KEY (campaign_id) REFERENCES public.campaigns(id) ON DELETE SET NULL;


--
-- Name: generated_contents generated_contents_created_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.generated_contents
    ADD CONSTRAINT generated_contents_created_by_user_id_fkey FOREIGN KEY (created_by_user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: generated_contents generated_contents_reviewed_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.generated_contents
    ADD CONSTRAINT generated_contents_reviewed_by_user_id_fkey FOREIGN KEY (reviewed_by_user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: generated_contents generated_contents_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.generated_contents
    ADD CONSTRAINT generated_contents_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: knowledge_documents knowledge_documents_asset_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.knowledge_documents
    ADD CONSTRAINT knowledge_documents_asset_id_fkey FOREIGN KEY (asset_id) REFERENCES public.media_assets(id) ON DELETE SET NULL;


--
-- Name: knowledge_documents knowledge_documents_created_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.knowledge_documents
    ADD CONSTRAINT knowledge_documents_created_by_user_id_fkey FOREIGN KEY (created_by_user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: knowledge_documents knowledge_documents_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.knowledge_documents
    ADD CONSTRAINT knowledge_documents_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: media_assets media_assets_campaign_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.media_assets
    ADD CONSTRAINT media_assets_campaign_id_fkey FOREIGN KEY (campaign_id) REFERENCES public.campaigns(id) ON DELETE SET NULL;


--
-- Name: media_assets media_assets_uploaded_by_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.media_assets
    ADD CONSTRAINT media_assets_uploaded_by_user_id_fkey FOREIGN KEY (uploaded_by_user_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: media_assets media_assets_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.media_assets
    ADD CONSTRAINT media_assets_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- Name: workspace_members workspace_members_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.workspace_members
    ADD CONSTRAINT workspace_members_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: workspace_members workspace_members_workspace_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: growthdesk
--

ALTER TABLE ONLY public.workspace_members
    ADD CONSTRAINT workspace_members_workspace_id_fkey FOREIGN KEY (workspace_id) REFERENCES public.workspaces(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--

\unrestrict KdeUp3OxUMrN4fmBCQ9ZEeCjfUp37qFkHn7UgDlna6AbJEZaxmxIeJySLXhcoKF

