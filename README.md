# Paleo Reader

[Try the Sanbao Cave demo on GitHub Pages](https://omeryilmazlar.github.io/paleo-reader/). It opens a snapshot of all six datasets and supports preview, copy and download. The Python application below provides live lookup for arbitrary study IDs and the REST API.

Turn a NOAA Paleoclimatology study ID into downloadable JSON measurements. Paste a study ID or landing-page URL into the web interface, or call the same converter through its HTTP API. Python runs the converter and serves the interface. A browser, a connection to NOAA and Python 3.10+ are sufficient. No NOAA account, API key, database or JavaScript build step is required.

## Run locally

From the project directory on Windows, run the following in PowerShell.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

On macOS or Linux, use these commands.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open [Paleo Reader on localhost](http://127.0.0.1:8765/). Choose **Sanbao Cave** to load the example. The selection initially covers all six datasets. Pick a core under **Preview and export** to see its rows, open its source, or copy or download its complete JSON. A long preview ends after 8,000 characters. Copy and Download include the entire selection. Stop a foreground server with Ctrl+C.

## Direct API access

Expand any dataset in the workspace to browse its measurement table, 25 rows at a time. **Download CSV** saves every measurement row from that dataset with its original columns. Each file keeps its own schema. Blank cells represent missing observations, and chronology tables remain available in the JSON export. Your browser's download settings determine the destination folder.

| Request | Response |
| --- | --- |
| [GET /api/studies/10445](http://127.0.0.1:8765/api/studies/10445) | Study details and all linked dataset results |
| [GET /api/studies/10445?view=catalog](http://127.0.0.1:8765/api/studies/10445?view=catalog) | List of advertised files and dataset numbers, without downloading their contents |
| [GET /api/studies/10445/datasets/1](http://127.0.0.1:8765/api/studies/10445/datasets/1) | One complete file result. File 1 currently corresponds to SB49. |
| [GET /api/studies?study=…](http://127.0.0.1:8765/api/studies?study=https%3A%2F%2Fwww.ncei.noaa.gov%2Faccess%2Fpaleo-search%2Fstudy%2F10445) | Accepts a URL-encoded study link or ID |

For example, save the collective response from a terminal using the following command. On Windows use `curl.exe`.

```sh
curl --fail --output sanbao.json http://127.0.0.1:8765/api/studies/10445
```

Each successful dataset includes its site, NOAA table ID, dataset name, source URL, variable definitions supplied by NOAA, ordered column names, row count and an array of records. The first SB49 measurement is shown below.

```json
{"sample":"sb49-2","depth_mm":2,"age_calBP":10206,"d18Ovpdb":-10.038}
```

Study responses use HTTP 200 for a successfully read catalog, including studies with no files or a mix of successful and failed conversions. Inspect each dataset's `status`. A failed entry includes `error`, `httpStatus` and the original source link when available. Individual requests return the corresponding HTTP status directly. HTTP 400 indicates invalid input, 404 an unknown study or file number, 413 a conversion limit, 422 an unsupported or ambiguous file, and 502 an upstream failure. Retry a transient failure using the individual endpoint.

## How conversion works

The forum poster identified six datasets in NOAA study 10445. NOAA's search response describes the study and links its files through `study[].site[].paleoData[].dataFile[]`. Paleo Reader visits every entry, including entries on additional sites or tables, and reads the files themselves. File numbers follow catalog order and may change if NOAA updates a study. The source URL and NOAA table ID are included for provenance. [Original question](https://cassiopaea.org/forum/threads/looking-for-help-to-retrieve-noaa-paleoclimatic-data-via-json-code.58506/) · [NOAA API documentation](https://www.ncei.noaa.gov/access/paleo-search/api) · [Study landing page](https://www.ncei.noaa.gov/access/paleo-search/study/10445) · [Actual study metadata](https://www.ncei.noaa.gov/access/paleo-search/study/search.json?NOAAStudyId=10445) · [Original SB49 measurements](https://www.ncei.noaa.gov/pub/data/paleo/speleothem/asia/china/sanbao2010-sb49-noaa.txt)

- **NOAA templates.** Reads a single explicit `# Data:` section with a header and tab- or comma-delimited records. Earlier unprefixed lines can belong to a wrapped abstract and are ignored. A contiguous commented tab-separated table immediately below `# Chronology_Table:` is exported separately under `chronology`. Its rows do not contribute to the measurement row count.
- **CSV and TSV.** Reads rectangular files with one unique, non-empty header per column. Quoted commas, quoted newlines in standalone CSV/TSV, blank cells and trailing delimiters are supported. Original header spelling, case and order are retained.
- **Numbers and text.** Decimal parsing and decimal-aware JSON encoding preserve numeric values, including large integers and significant trailing decimal zeros. Legal JSON number syntax can change the spelling of a token such as `+.50`. The browser uses the server's JSON text for export. Downstream consumers should use a decimal-aware parser if exact arithmetic is required. NOAA character declarations keep numeric-looking sample IDs as strings. Without a declaration, numeric-looking fields are interpreted as numbers.
- **Missing data.** Empty or whitespace-only fields and the case-insensitive markers `NA`, `N/A`, `NaN`, `#N/A` and `null` become JSON `null`. File-declared missing markers are scoped to their table. Numeric equivalents of a declared numeric sentinel match in numeric fields. Undeclared sentinel numbers such as `-999` remain numbers. Other text is retained.

## Coverage and limits

Discovery covers files linked from NOAA's study data tables. Auxiliary links embedded only in publications, archives, or free-text notes are outside this scope. External hosts, directory listings, binary encodings, spreadsheets, NetCDF, ZIP, PDF, legacy fixed-width tree-ring formats and free-form reports are unsupported. Files with duplicate headers, malformed row widths or multiple primary Data sections receive file-level errors. Data-section records in NOAA templates must occupy a single physical line. Chronology layouts outside the documented pattern require inspection of the original file. UTF-8 with or without BOM is preferred, with Latin-1 fallback. No unit conversion, interpolation or deduplication is performed. A supplemental CSV may contain parameters or derived results, so consult its NOAA description before analysing it.

Downloads are restricted to HTTPS on the configured NOAA archive hosts, including redirects. Each upstream read has a 20-second socket timeout. The converter accepts up to 8 MiB per file, 32 MiB of accepted data per collective request, and 500,000 cells per table. Large studies can take time because files are fetched sequentially. Use the catalog and individual endpoints to avoid a full-study fetch. Results are assembled in memory and each request reads NOAA afresh. Availability depends on the archive.

## Verification

Tested with Python 3.12 on Windows. The live suite independently downloads each of the six Sanbao originals, reads the source tables, and compares every header, cell, null and row in order against the API response. It also checks the retained decimal scale. The following counts describe the files retrieved during verification.

| Sanbao core | Measurement rows | Missing d18Ovpdb | Chronology rows |
| --- | ---: | ---: | ---: |
| SB49 | 159 | 1 | 7 |
| SB44 | 105 | 0 | 6 |
| SB43 | 489 | 1 | 25 |
| SB27 | 154 | 4 | 7 |
| SB26 | 261 | 2 | 5 |
| SB10 | 265 | 0 | 16 |
| **Total** | **1,433** | **8** | **66** |

| Additional study | Live result |
| --- | --- |
| [10443 · Yamen Cave](https://www.ncei.noaa.gov/access/paleo-search/study/10443) | 1,020 measurement rows |
| [10444 · Xinya Cave](https://www.ncei.noaa.gov/access/paleo-search/study/10444) | 185 measurement rows |
| [10446 · Natural Arch tree rings](https://www.ncei.noaa.gov/access/paleo-search/study/10446) | Four template files with 495 rows each. Five legacy or report files returned individual errors. |
| [16617 · Code Lake fire history](https://www.ncei.noaa.gov/access/paleo-search/study/16617) | One template and two CSVs with 471, 471 and 504 rows. A PDF, an XLS workbook and a parameter CSV with empty headers returned individual errors. |

With the project virtual environment active, run `python -m unittest discover -v` for offline tests. The live tests are opt-in because archive contents can change.

```powershell
$env:NOAA_LIVE = "1"
.\.venv\Scripts\python.exe -m unittest tests.test_live -v
```

On macOS or Linux run `NOAA_LIVE=1 .venv/bin/python -m unittest tests.test_live -v`.

The optional browser test exercises preview, clipboard and downloads for all seven selections, invalid input and mobile-width overflow. Start the server first. Install Playwright in the test environment with `python -m pip install playwright`, then `python -m playwright install chromium`. Set `NOAA_BROWSER=1` and run `python -m unittest tests.test_browser -v`. Set `BROWSER_CHANNEL=msedge` to use installed Microsoft Edge or `PALEO_URL` to test a different local address. Browser automation is optional for running the application.

## Deploy

For the static demonstration, run `python build_demo.py` with the requirements installed and NOAA accessible. Commit the generated `docs/` directory and configure GitHub Pages to publish from `main`, folder `/docs`. The demo needs no server or keys at runtime.

Install the requirements on a Python host with outbound HTTPS access to NOAA. Set its working directory to this project and configure the service start command as `.venv/bin/python app.py` on Linux or `.venv\Scripts\python.exe app.py` on Windows. The included Waitress WSGI server serves the application and its static assets. Configure the host's process manager to restart the command after exits or reboots.

The default bind address is `127.0.0.1:8765`. Behind a same-host reverse proxy, keep that binding and forward incoming HTTPS traffic to it. For a container or hosting platform that supplies its own ingress, set `HOST=0.0.0.0` and `PORT` to the assigned port. Set the proxy's response timeout to allow for multiple NOAA downloads. Use HTTPS for browser clipboard access outside localhost. After deployment, open the homepage and request `/api/studies/10445/datasets/1` to verify both static assets and outbound connectivity.
