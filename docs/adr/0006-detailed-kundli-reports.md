# ADR 0006: Detailed calculation-backed kundli reports

Status: implemented locally, pending deployment and independent practitioner/reference review.

The default Kundli PDF renderer now produces the detailed edition with a minimum of 50 pages. It uses one JSON calculation snapshot for 16 South Indian divisional charts, nine natal records, panchang/bhavas, seven Shadbala breakdowns, SAV/BAV grids and complete Vimshottari MD/AD/PD tables within the engine's supplied birth-clipped cycle. No generated personal predictions or filler pages are added. The existing report API and artifact storage flow are unchanged; PDF jobs request at least dasha level 3, including when callers use the old level-2 default.

The report discloses configuration, engine/report versions, UTC period timestamps, and a snapshot SHA-256. The renderer rejects missing vargas, invalid sign/degree/house data, missing or discontinuous dasha trees, incomplete nine-lord coverage, inconsistent strength/Ashtakavarga totals and conflicting report input/settings. It uses bundled Noto fonts with shaping. Headers repeat across table continuations and every major section has a PDF bookmark.

Validation: regression tests extract the PDF and compare every PD name/start/end row to the engine snapshot, verify all 16 chart pages and the 50-page minimum; negative tests reject deliberately damaged snapshots. Existing dasha/varga/strength/Ashtakavarga and golden-harness tests were run. The reference fixture sample produced 77 pages, with 9 MD, 78 AD and 697 PD entries; all pages were rendered for layout review. These checks establish rendering fidelity and internal consistency, not independent proof of every astrological convention.

Release: restart/redeploy the backend PDF worker with these sources and the existing bundled assets/fonts. Generate a new report; previously saved artifacts remain unchanged. Full live Redis/PostgreSQL job processing was not exercised in this local check.

Limits: English report labels, South Indian chart style, MD/AD/PD only. Sookshma, Yogini report pages, birth-time sensitivity, multilingual report text and externally reviewed narrative interpretations are not included. Predictive claims are not scientifically established and are not represented as measured facts.
