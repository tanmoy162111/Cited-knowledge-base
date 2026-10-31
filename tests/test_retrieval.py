from kb.retrieve import evidence_status

DASH = "–"


def test_keyword_search_finds_exact_product_code(retriever):
    res = retriever.retrieve("What is ZB-4400 made of?")
    assert res.status == "ok"
    assert res.hits[0].chunk.page_label == f"9{DASH}3"
    assert "keyword" in res.hits[0].methods


def test_everyday_wording_reaches_technical_wording(retriever):
    assert "corrosion" in retriever.index.query_terms("rusting")          # synonym lexicon expands the query
    res = retriever.retrieve("Do steel fasteners rust in wet wood?")
    assert res.status == "ok"
    assert res.hits[0].chunk.page_label == f"9{DASH}3"


def test_semantic_channel_contributes(retriever):
    hits = retriever.index.search("how fast can I heat widgets before building them", 5)
    assert hits and hits[0].semantic > 0
    assert hits[0].chunk.page_label == f"9{DASH}2"


def test_unknown_product_code_is_flagged(retriever):
    res = retriever.retrieve("What is the load rating of the QX-9000 widget?")
    assert res.status == "unknown_identifier" and res.unknown_ids == ["QX-9000"] and res.hits == []


def test_known_code_is_not_flagged(retriever):
    assert retriever.index.has_unknown_identifier("Tell me about ZB-4400") == []


def test_ordinary_hyphenated_words_are_not_codes(retriever):
    assert retriever.index.has_unknown_identifier("a 1-inch board and a 2-by-4 and 16d nails") == []


def test_unrelated_question_has_no_evidence(retriever):
    res = retriever.retrieve("Who won the football world cup?")
    assert res.status == "no_evidence"


def test_metadata_survives_retrieval(retriever):
    h = retriever.retrieve("pilot hole diameter for fasteners").hits[0]
    assert (h.chunk.doc_id, h.chunk.page_label, h.chunk.pdf_page) == ("fixture", f"9{DASH}3", 3)
    assert h.chunk.doc_title.startswith("Synthetic Widgets")


def test_empty_hits_mean_no_evidence():
    assert evidence_status([]) == "no_evidence"
