"""The derived tables, in build order: each builder also sees the tables listed
before it. A new derived table is one stage module plus one line here."""

from __future__ import annotations

from enrich import DerivedTable
from enrich import amendment_clauses as amendment_clauses_stage
from enrich import central_act_index as central_act_index_stage
from enrich import central_supplement as central_supplement_stage
from enrich import central_supplement_documents as central_supplement_documents_stage
from enrich import central_supplement_sections as central_supplement_sections_stage
from enrich import commencements as commencements_stage
from enrich import constitution_amendments as constitution_amendments_stage
from enrich import events as events_stage
from enrich import judicial_events as judicial_events_stage
from enrich import jurisdictions as jurisdictions_stage
from enrich import regulator_instruments as regulator_instruments_stage
from enrich import section_versions as section_versions_stage
from enrich import state_act_amendments as state_act_amendments_stage
from enrich import state_act_documents as state_act_documents_stage
from enrich import state_act_sections as state_act_sections_stage
from enrich import state_acts as state_acts_stage
from enrich import state_amendments as state_amendments_stage
from enrich import subordinate_legislation as subordinate_legislation_stage
from enrich import subordinate_texts as subordinate_texts_stage
from enrich import work_section_versions as work_section_versions_stage

DERIVED_TABLES: list[DerivedTable] = [
    events_stage.TABLE,
    judicial_events_stage.TABLE,
    jurisdictions_stage.TABLE,
    state_amendments_stage.TABLE,
    section_versions_stage.TABLE,
    state_act_documents_stage.TABLE,
    state_acts_stage.TABLE,
    state_act_amendments_stage.TABLE,
    state_act_sections_stage.TABLE,
    central_supplement_documents_stage.TABLE,
    central_supplement_stage.TABLE,
    central_supplement_sections_stage.TABLE,
    central_act_index_stage.TABLE,
    commencements_stage.TABLE,
    amendment_clauses_stage.TABLE,
    work_section_versions_stage.TABLE,
    constitution_amendments_stage.TABLE,
    subordinate_legislation_stage.TABLE,
    subordinate_texts_stage.TABLE,
    regulator_instruments_stage.TABLE,
]
