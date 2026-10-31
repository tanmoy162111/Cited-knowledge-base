# Document source register

| Field | Value |
|---|---|
| Document | *Wood Handbook: Wood as an Engineering Material*, General Technical Report FPL-GTR-282 |
| Publisher / author | USDA Forest Service, Forest Products Laboratory (Madison, Wisconsin) |
| Published | March 2021 |
| Official page | https://research.fs.usda.gov/treesearch/62200 |
| File downloaded | https://research.fs.usda.gov/download/treesearch/62200.pdf (103,951,597 bytes, 546 PDF pages) |
| Retrieved | 2026-10-27 |
| SHA-256 | `f0b488c5637614d8e69a07abf796f9e32d7a8df956ee75ab5cc5f64f3bd5ee6f` |
| Indexed portion | Chapter 4 (PDF pp. 95-116), Chapter 8 (pp. 205-232) and Chapter 13 (pp. 323-343): 71 pages processed into 384 passages. Pages that hold only reference lists (4-21, 4-22, 8-27, 8-28, 13-21) are skipped on purpose and reported as warnings. |
| Why this document | A real, authoritative building-trade technical manual: moisture, fasteners and drying are questions a trade-supplies customer actually asks. |

## Licence and permission status

* **Status: public domain in the United States (inferred), not explicitly stated in the PDF.**
* Reasoning: the handbook is written by US Forest Service employees as part of their official duties and published by the agency. Works of the US federal government are not eligible for copyright in the United States (17 U.S.C. section 105).
* **Uncertainties (please read):**
  1. The PDF has no explicit "public domain" or licence statement. The inference above is standard but is not written permission.
  2. Individual figures or tables in a federal publication can be reproduced from third parties and carry their own rights. This project indexes **text only** and does not redistribute figures.
  3. The handbook says a limited number of free printed copies are available and that it is available online, which is consistent with free distribution but is not a licence.
  4. Outside the United States, reuse rules may differ.
* The PDF (104 MB) is **not committed** to this repository. `data/raw/` is git-ignored. Anyone can re-download it with the command below; the ingestion step refuses a file whose checksum differs from the one above.
* No supplier, customer or client permission is claimed or implied anywhere in this project. Nothing here is endorsed by USDA. The trade names mentioned in the handbook text are the handbook's own, and USDA states that their use "does not imply endorsement".

## How to obtain the source file

```bash
mkdir -p data/raw
curl -L -o data/raw/wood-handbook-fpl-gtr-282.pdf https://research.fs.usda.gov/download/treesearch/62200.pdf
sha256sum data/raw/wood-handbook-fpl-gtr-282.pdf   # must equal the SHA-256 above
```

Note: several other US agency sites (for example OSHA and EPA) returned HTTP 403 to scripted downloads when this project was set up, which is why they were not used.

## Synthetic test fixture

The unit tests build a tiny **synthetic** PDF (an imaginary "widgets" manual) on the fly. It is test data only, is never described as a real source, and is not part of the indexed collection.
