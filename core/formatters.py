"""
core/formatters.py
------------------
Central utility for formatting retrieved chunks into optimal strings
for LLM prompt context injection.

Prevents duplication of formatting logic between the API and MCP server.
"""

from typing import Any

def compile_xml_context(results: list[Any]) -> str:
    """
    Compiles a list of retrieved chunks into an LLM-optimized string.
    
    Architectural Decision: Why XML instead of JSON?
    We use the Anthropic-recommended "Hybrid Delimiter Pattern". 
    Raw JSON arrays contain excessive brackets, quotes, and escape characters 
    which waste tokens and confuse the LLM. By wrapping clean Markdown content 
    inside strict XML tags (<rfp_reference_materials> and <document>), we 
    create clear psychological boundaries for the LLM. 
    
    This practically eliminates context-bleed and forces the LLM to cite 
    the exact 'source' and 'page' attributes defined in the tags.
    """
    if not results:
        return "<rfp_reference_materials>\n  No relevant information found in knowledge base.\n</rfp_reference_materials>"
        
    lines = [
        "<rfp_reference_materials>",
        "  When drafting answers, mirror the tone, formality, and level of detail of these passages; avoid generic AI or marketing filler unless it appears here.",
        "  Answer as the company (we/our) in paragraphs, not as a summary of 'the documents' or 'the RFP response'.",
    ]
    for i, res in enumerate(results, 1):
        # We use getattr to safely handle both dataclass and pydantic models
        source = getattr(res, "source", "Unknown")
        page = getattr(res, "page", "?")
        doc = getattr(res, "document", "").strip()
        score = getattr(res, "rerank_score", None)
        score_attr = f' relevance="{score:.3f}"' if score is not None else ""

        lines.append(f'  <document index="{i}" source="{source}" page="{page}"{score_attr}>')
        lines.append(f'    {doc}')
        lines.append(f'  </document>')
        
    lines.append("</rfp_reference_materials>")
    return "\n".join(lines)
