"""Environment configuration. Secret representations never contain credential values."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CW_", env_file=ROOT / ".env", extra="ignore")
    database_url: SecretStr = SecretStr("")
    db_password: SecretStr = SecretStr("")
    admin_token: SecretStr = SecretStr("")
    broker_url: str = "redis://127.0.0.1:16379/0"
    qdrant_url: str = "http://127.0.0.1:16333"
    model_url: str = "http://127.0.0.1:18081"
    equation_converter_manifest: Path | None = None
    local_research_manifest: Path | None = None
    # Explicit candidate override; released/default retrieval keeps its original 20.
    structural_rerank_pool_size: int = Field(default=20, ge=20, le=60, strict=True)
    structural_multi_source_binding_ms: Literal[2000, 5000] = 2000
    structural_paired_record_layout: bool = False
    structural_bound_reads: bool = False
    structural_fallback_line_continuation: bool = False
    structural_fallback_paragraph_completion: bool = False
    structural_scoped_clause_completion: bool = False
    structural_passage_selection: Literal[
        "off",
        "relevance-v1",
        "coverage-v1",
        "all-seeds-v3",
        "retain-v3",
        "retain-local-v3",
        "retain-structures-v3",
        "retain-conditions-v4",
        "retain-units-v4",
        "retain-examples-v4",
        "retain-edges-v4",
        "retain-links-v4",
        "retain-lookups-v4",
        "retain-references-v4",
        "retain-related-v4",
        "retain-operands-v4",
        "retain-facets-v4",
        "retain-rule-blocks-v4",
        "retain-open-records-v4",
        "retain-linked-examples-v4",
        "retain-section-command-v4",
        "retain-interior-condition-v4",
        "retain-named-entries-v4",
        "retain-ranked-entries-v4",
    ] = "off"
    structural_passage_budget: Literal["legacy-v1", "fixed-4096", "adaptive-v3"] = "legacy-v1"
    structural_source_corridor_completion: bool = False
    structural_source_corridor_sentence_completion: bool | Literal["single-passage", "seed-sentences"] = False
    structural_ranked_paragraph_completion: bool = False
    structural_ranked_paragraph_admissions: Literal[2, 3] = 2
    structural_ordinary_seed_profile: Literal["ranked-five-v1", "adjacent-ranked-v1"] = "ranked-five-v1"
    structural_paragraph_budget_order: bool = False
    structural_fallback_open_boundary_completion: bool = False
    structural_fallback_labelled_branch_completion: bool = False
    structural_fallback_markdown_page_opening: bool = False
    structural_native_parent_completion: bool = False
    structural_native_source_identity: bool = False
    structural_lexical_query: bool = False
    structural_source_option_aliases: bool = False
    structural_retired_topic_projection: bool = False
    structural_navigation_query: bool = False
    structural_navigation_units: bool = False
    structural_navigation_conjunct_lists: bool = False
    structural_navigation_unique_anchor_units: bool = False
    structural_navigation_version_blend: bool = False
    structural_navigation_batch_seed_counts: bool = False
    structural_navigation_direct_atom_json: bool = False
    structural_navigation_source_lists: bool = False
    structural_navigation_route_coverage: bool = False
    structural_navigation_source_dependencies: bool = False
    structural_navigation_bibliography_series: bool = False
    structural_navigation_linked_rule: bool = False
    structural_navigation_coordinated_reference: bool = False
    structural_navigation_adjacent_condition: bool = False
    structural_navigation_adjacent_companion: bool = False
    structural_navigation_source_expressions: bool = False
    structural_navigation_coordinated_page_breaks: bool = False
    structural_navigation_closed_governed_lists: bool = False
    structural_navigation_external_lists_only: bool = False
    structural_navigation_binding_ms: Literal[2000, 5000] = 2000
    structural_navigation_anchor_limit: Literal[6, 8, 12] = 6
    structural_navigation_capacity: Literal["legacy-v1", "whole-rules-v1", "rule-extension-v1"] = "legacy-v1"
    interpretation_fact_selection: bool = False
    interpretation_state_writes: bool = False
    # Explicit development profile; legacy messages and state authority stay available.
    interpretation_memory_lifecycle: bool = False
    turn_memory: Literal["off", "linked-v4", "effects-v4", "lifecycle-v4"] = "off"
    conversation_unpublished_review: bool = False
    # Opt in only for source-bound annotations prepared by the local operator.
    reading_research_enabled: bool = False
    reading_revision_links_enabled: bool = False
    reading_study_comparisons_enabled: bool = False
    reading_study_basis_enabled: bool = False
    reading_matched_differences_enabled: bool = False
    reading_topic_evolution_enabled: bool = False
    reading_research_briefs_enabled: bool = False
    reading_source_checks_enabled: bool = False
    reading_source_capture_enabled: bool = False
    reading_section_browse_enabled: bool = False
    reading_pdf_areas_enabled: bool = False
    reading_figure_notes_enabled: bool = False
    reading_pdf_session_enabled: bool = False
    reading_pdf_leads_enabled: bool = False
    reading_pdf_check_enabled: bool = False
    reading_pdf_pairs_enabled: bool = False
    reading_pdf_spreads_enabled: bool = False
    reading_pdf_arithmetic_enabled: bool = False
    reading_skim_enabled: bool = False
    reading_section_guides_enabled: bool = False
    reading_question_guides_enabled: bool = False
    reading_scoped_guides_enabled: bool = False
    reading_source_roles_enabled: bool = False
    reading_contribution_trace_enabled: bool = False
    reading_notes_enabled: bool = False
    reading_linked_followups_enabled: bool = False
    reading_explicit_replies_enabled: bool = False
    reading_condition_checks_enabled: bool = False
    reading_condition_passages_enabled: bool = False
    reading_decision_scope_enabled: bool = False
    reading_quantity_review_enabled: bool = False
    reading_table_discussion_enabled: bool = False
    reading_table_readout_enabled: bool = False
    reading_row_review_enabled: bool = False
    reading_same_file_enabled: bool = False
    reading_authored_comparisons_enabled: bool = False
    reading_comparison_context_enabled: bool = False
    reading_evidence_roles_enabled: bool = False
    # Trusted deployment pins for verified Word layout metadata, never user input.
    reading_docx_layouts: dict[str, str] = Field(default_factory=dict, max_length=8)
    reading_schedules_enabled: bool = True
    reading_meetings_enabled: bool = True
    reading_recorded_agenda_enabled: bool = False
    reading_proceedings_enabled: bool = False
    # Optional local navigation spellings. Match registered publishers only.
    reading_publisher_aliases: dict[str, str] = {}
    # Local glossary for locating terms. No assertions or authority.
    reading_term_aliases: dict[str, tuple[str, ...]] = {}
    reading_proposals_enabled: bool = False
    reading_proposal_headings_enabled: bool = False
    reading_proposal_scope_enabled: bool = False
    reading_proposal_reasons_enabled: bool = False
    reading_reason_clauses_enabled: bool = False
    reader_only: bool = False
    provider_pem_in_memory: bool = False
    interpretation_state_replacements: bool = False
    interpretation_state_use_profile: Literal["legacy-v1", "exclusive-v1", "exclusive-return-v2"] = (
        "legacy-v1"
    )
    interpretation_context_profile: Literal["legacy-v1", "decision-first-v1"] = "legacy-v1"
    # Opt-in application routing decision; never expands the three-route wire contract.
    interpretation_route_fallback: bool = False
    interpretation_source_balanced_routes: bool = False
    interpretation_active_choice: bool = False
    interpretation_independent_after_clarification: bool = False
    interpretation_state_actions: bool = False
    conversation_clarification_profile: Literal[
        "strict-v1", "control-payload-v1", "provenance-and-payload-v2", "validated-provenance-v3"
    ] = "strict-v1"
    interpretation_history_input: Literal["audit-and-signals-v1", "typed-signals-v1"] = "audit-and-signals-v1"
    interpretation_contract: Literal[
        "relevance-v1",
        "relevance-v2",
        "relevance-v3",
        "relevance-v4",
        "relevance-v5",
        "relevance-v6",
        "relevance-v7",
        "relevance-v8",
        "relevance-v9",
        "relevance-v10",
        "relevance-v11",
        "relevance-v12",
        "relevance-mode-v1",
    ] = "relevance-v1"
    refusal_protocol: Literal["exact-v1", "terminal-optional-v2"] = "exact-v1"
    model_token: SecretStr = SecretStr("")
    blob_root: Path = ROOT / ".runtime/blobs"
    web_root: Path = ROOT / "apps/web/dist"
    workspace_id: UUID = uuid5(NAMESPACE_URL, "citeweave-personal-workspace")
    deepseek_api_key: SecretStr = Field(default=SecretStr(""), validation_alias="DEEPSEEK_API_KEY")
    deepseek_model: Literal["deepseek-flash"] = "deepseek-flash"
    # Match the existing 35s call envelope; 25 restores the former read policy.
    deepseek_read_timeout_seconds: Literal[25, 35] = 35
    conversation_runtime_policy: Path | None = None
    conversation_tokenizer: Path | None = None
    evaluation_workspace_root: Path | None = None
    telecom_answer_prompt: Literal[
        "answer-telecom-v1",
        "answer-telecom-consistency-v1",
        "answer-quality-recovery-v2",
        "answer-quality-recovery-v3",
        "answer-semantic-closure-v1",
        "answer-semantic-closure-v2",
        "answer-claim-binding-v1",
        "answer-evidence-first-v1",
        "answer-evidence-first-v2",
    ] = "answer-telecom-v1"
    generation_arithmetic_witnesses: bool = False
    generation_answerability: bool = False
    generation_local_claims: bool = False
    turn_recent_correction: bool | Literal["selected-count"] = False
    turn_replacement_binding: bool = False
    turn_lookup_evidence: Literal["off", "bindings", "document"] = "off"
    turn_topic_echo: bool = False
    turn_withdrawal_binding: bool = False
    turn_constraint_scope: bool = False
    turn_lookup_topic: bool = False
    turn_subject_offer: bool = False
    turn_reference_option: bool = False
    turn_same_predicate: bool = False
    turn_binary_reference: bool = False
    turn_owner_change: bool = False
    turn_scenario_reference: bool = False
    turn_note_intent: bool = False
    turn_notes_owner: bool = False
    turn_parallel_quotes: bool = False
    turn_note_scope: bool = False
    turn_example_scope: bool = False
    turn_example_choices: bool = False
    turn_joint_subject: bool = False
    turn_substitution_option: bool = False
    turn_note_attribution: bool = False
    turn_independent_question: bool = False
    turn_first_mention: bool = False
    turn_require_revision: bool = False
    turn_empty_roles: bool = False
    generation_record_output: bool = False
    generation_consistency: bool = False
    generation_option_scope: bool = False
    generation_physical_links: bool = False
    generation_pdf_excerpts: bool | Literal["examples"] = False
    generation_tex_arithmetic: bool = False
    generation_signed_groups: bool = False
    interpretation_empty_catalogue: bool = False
    conversation_citation_presentation: Literal[
        "strict-inline-v1",
        "observed-groups-v1",
        "observed-groups-and-ranges-v2",
        "observed-expressions-v3",
        "observed-native-passages-v4",
    ] = "strict-inline-v1"
    release_identity: Literal["citeweave-portfolio-alpha-e0"] | None = None
    lease_seconds: int = Field(default=30, ge=5, le=300)
    max_attempts: int = Field(default=3, ge=1, le=5)
    monthly_budget_yuan: float = Field(default=50, gt=0, le=50)
    query_deadline_seconds: int = Field(default=60, ge=10, le=120)
    max_active_queries: int = Field(default=1, ge=1, le=8)
    ingestion_deadline_seconds: int = Field(default=900, ge=30, le=7200)
    provider_attempts: int = Field(default=2, ge=1, le=3)
    model_attempts: int = Field(default=2, ge=1, le=3)
    model_read_timeout_seconds: int = Field(default=15, ge=1, le=120, strict=True)
    structural_retrieval_timeout_seconds: int = Field(default=25, ge=1, le=120, strict=True)
    structural_context_tokenizer: Literal["gateway", "local-bge-v1"] = "gateway"
    structural_context_tokenizer_path: Path | None = None
    structural_rerank_timeout_seconds: int = Field(default=10, ge=1, le=90, strict=True)
    retry_backoff_seconds: float = Field(default=0.5, ge=0, le=3)
    breaker_threshold: int = Field(default=3, ge=2, le=10)
    breaker_cooldown_seconds: int = Field(default=20, ge=1, le=120)
    fault_root: Path | None = None
    enable_faults: bool = False

    def db_url(self):
        from sqlalchemy import URL

        explicit = self.database_url.get_secret_value()
        if explicit:
            return explicit.replace("postgresql://", "postgresql+psycopg://", 1)
        return URL.create(
            "postgresql+psycopg",
            username="citeweave",
            password=self.db_password.get_secret_value(),
            host="127.0.0.1",
            port=15432,
            database="citeweave",
        )

    def gateway_token(self):
        import hashlib

        return (
            self.model_token.get_secret_value()
            or hashlib.sha256(("model-gateway:" + self.admin_token.get_secret_value()).encode()).hexdigest()
        )


@lru_cache
def settings():
    return Settings()
