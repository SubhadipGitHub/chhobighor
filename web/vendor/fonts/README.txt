Fonts for Chhobighor's titles and the couple's names (served by the app; nothing is
downloaded at runtime). Each is the Google Fonts subset, unchanged.

- Rozha One (Indian Type Foundry), SIL Open Font License 1.1: OFL-rozhaone.txt
  rozha-latin.woff2 (Latin), rozha-devanagari.woff2 (Hindi)
- Galada (Jeremie Hornus, Yoann Minet), SIL Open Font License 1.1: OFL-galada.txt
  galada-bengali.woff2 (Bengali)

web/brand.css loads them with unicode-range, so a phone only downloads the script it shows.
