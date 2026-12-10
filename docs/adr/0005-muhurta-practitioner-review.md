# Muhurta practitioner-method review: engine 1.8.1

This is a review of published practitioner guidance, not an interview or certification by priests.

Sources reviewed:
- https://www.mypanchang.com/learn.php — sunrise-based days, local lagna, Tarabala and paksha-dependent Chandrabala.
- https://www.drikpanchang.com/panchang/chandrabalam/chandrabalam-timings.html — baseline good houses 1,3,6,7,10,11; other houses require caution/review. This differs from the paksha-extension convention.
- https://www.drikpanchang.com/muhurat/panchaka-rahita-muhurat.html — local intraday Panchaka windows.

Method: choose the ceremony and regional school; compute local panchanga and sunrise; screen event-specific tithi/nakshatra/weekday; exclude applicable timing intervals; check local lagna and Panchaka; apply the participants' natal compatibility; then rank the surviving windows. Hora or a favourable yoga must not alone certify a wedding or house-entry time.

The existing four-number Panchaka arithmetic already uses tithi 1–30 and the sunrise weekday. No universal Dhruvanka constant is added: published methods disagree, so silently mixing formulas would be wrong.

Change: standard telugu_amanta_purohita_v1 now receives the actual candidate paksha. It recognizes additional Moon houses 2/5/9 in Shukla and 4/12 in Krishna. Eighth-house Moon remains excluded as an explicit conservative exception. Unsupported houses are caution rather than neutral. Strict and legacy behavior remains intact. Full-day shortcut checks remain conservative: standard mode does not reject 4/12 all day, while strict mode deliberately retains its rejection.

This affects personal compatibility only when birth anchors are supplied. General calendar windows are not personalized muhurthas. Classical source editions, regional exceptions, wedding couple checks and final priest acceptance still require independent validation. No claim is made that all Indian astrologers use one algorithm.
