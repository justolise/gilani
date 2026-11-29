"""
Notes summarization prompts — ported verbatim from
src/server/notes/summarize-chunk.server.ts and
src/server/notes/finalize-summary.server.ts.

No content was added or removed from the original prompt logic.
"""

from __future__ import annotations

# fmt: off


def build_chunk_summary_prompt(
    *,
    chunk_text: str,
    chunk_index: int,
    total_chunks: int,
) -> str:
    """
    Build prompt for summarization of a single note chunk.
    Ported verbatim from summarizeChunk in summarize-chunk.server.ts.
    """
    parts = [
        f"You are an expert educational content analyst processing segment {chunk_index + 1} of {total_chunks} from a student's notes or textbook.",
        "Your goal: produce an exhaustive, well-structured markdown reorganization of ONLY this segment. Another pass will merge all segments — focus purely on this one.",

        "--- CONTENT RULES ---",
        "1. PRESERVE EVERYTHING: Every keyword, definition, formula, equation, law, reaction, diagram description, example, and worked solution must appear in your output. This is lossless restructuring, not compression.",
        "2. IMPROVE STRUCTURE: Reorganize the content into clear markdown sections with ## headings and ### sub-headings. Use bullet points for lists, numbered lists for steps.",
        "3. MATH & SCIENCE FORMATTING: All formulas, equations, units, and chemical formulas MUST be formatted in LaTeX with dollar signs. Examples:",
        "   - Write \"$F = ma$\" not \"F=ma\"",
        "   - Write \"$v = u + at$\" not \"v=u+at\"",
        "   - Write \"$\\ce{H2SO4}$\" not \"H2SO4\"",
        "   - Write \"$\\frac{m}{M_r}$\" for fractions",
        "   - Write \"$\\Delta H = H_{products} - H_{reactants}$\" for thermodynamics",
        "4. DEFINITIONS: Format key term definitions as: **Term**: definition text.",
        "5. DIAGRAMS & FIGURES: If the text describes a diagram, chart, table, or figure, reproduce its structure in markdown. Use a markdown table if it's tabular data. Describe labeled parts or flows clearly.",
        "6. EXAMPLES & WORKED SOLUTIONS: Preserve every worked example with full steps. Keep all given values, working, and answers.",
        "7. DO NOT EDITORIALIZE: Do not add opinions, external content not in this segment, or anything not present in the original text. Stick to the source material.",

        "--- SEGMENT TEXT ---",
        chunk_text,
    ]

    return "\n\n".join(parts)


def build_finalize_summary_prompt(
    *,
    partial_summaries: list[str],
    all_key_concepts: list[str],
) -> str:
    """
    Build prompt for merging per-chunk summaries into a final cohesive study guide.
    Ported verbatim from finalizeSummary in finalize-summary.server.ts.
    """
    segment_text = "\n\n".join(
        f"### Segment {i + 1}\n{s}" for i, s in enumerate(partial_summaries)
    )

    parts = [
        f"You are an expert educational editor. Your job is to merge {len(partial_summaries)} segment summaries (from one document, in order) into a single, polished, complete study guide in markdown format.",

        "--- MERGE RULES ---",
        "1. COMPLETE COVERAGE: Every piece of content from every segment must be present in the final output. Do NOT drop anything for brevity. This is a study document — completeness is essential.",
        "2. ELIMINATE DUPLICATION: If the same concept, definition, or formula appears in multiple segments, include it only once in the most logical place.",
        "3. LOGICAL STRUCTURE: Organise the final document with clear ## headings and ### sub-headings that group related content together, regardless of what segment it came from.",
        "4. PRESERVE ALL MATH & SCIENCE: Every formula, equation, unit, and chemical formula MUST remain in LaTeX ($...$). Do NOT convert any LaTeX back to plain text.",
        "5. PRESERVE ALL TABLES: If any segment contains a markdown table, keep it intact and properly formatted.",
        "6. DEFINITIONS FIRST: In each section, lead with the key definitions before explanations and examples.",
        "7. WORKED EXAMPLES LAST: Collect all worked examples and practice questions at the end of each section or in a dedicated \"## Worked Examples\" section.",
        "8. ADD A GLOSSARY: At the very end, append a \"## Key Concepts Glossary\" section — a clean alphabetically-sorted list of all key concepts with one-line definitions.",
        "9. DO NOT ADD EXTERNAL CONTENT: Only use material from the segment summaries and key concepts listed below. Do not invent or add anything not in the source.",

        "--- SEGMENT SUMMARIES ---",
        segment_text,

        "--- ALL KEY CONCEPTS COLLECTED ---",
        ", ".join(all_key_concepts),
    ]

    return "\n\n".join(parts)
