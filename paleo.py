"""Read NCEI study catalogs and convert their linked measurement tables."""
import csv
import io
import re
from decimal import Decimal
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from http.client import HTTPException

import simplejson as json

BASE = "https://www.ncei.noaa.gov/access/paleo-search/study/"
HOSTS = {"www.ncei.noaa.gov", "www1.ncdc.noaa.gov", "www.ncdc.noaa.gov"}
FILE_LIMIT = 8 * 1024 * 1024
STUDY_LIMIT = 32 * 1024 * 1024
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")


class Problem(Exception):
    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


def study_id(value):
    value = value.strip()
    if not value.isascii() or not value.isdigit():
        try:
            url = urlsplit(value)
            path = url.path.rstrip("/")
            if url.scheme in ("https", "http") and url.netloc.lower() in HOSTS:
                prefix = "/access/paleo-search/study/"
                if path == prefix + "search.json":
                    value = parse_qs(url.query).get("NOAAStudyId", [""])[0]
                elif path.startswith(prefix):
                    value = path[len(prefix):]
        except ValueError:
            pass
    if not re.fullmatch(r"[0-9]{1,12}", value) or not int(value):
        raise Problem("Enter a positive NOAA study ID or a NOAA Paleo Search study URL.", 400)
    return str(int(value))


def approved(url):
    try:
        parts = urlsplit(url)
        return parts.scheme == "https" and parts.netloc.lower() in HOSTS
    except ValueError:
        return False


class NOAARedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not approved(newurl):
            raise Problem("The download redirects outside the supported NOAA archive.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit=FILE_LIMIT):
    if not approved(url):
        raise Problem("Only HTTPS files on supported NOAA archive hosts can be fetched.")
    try:
        request = Request(url, headers={"User-Agent": "PaleoReader/1.0"})
        with build_opener(NOAARedirect()).open(request, timeout=20) as response:
            data = response.read(limit + 1)
    except HTTPError as exc:
        raise Problem(f"NOAA returned HTTP {exc.code}. Check the source link or retry later.", 502) from exc
    except (OSError, URLError, HTTPException) as exc:
        raise Problem("Could not complete the NOAA download. Check your connection and retry.", 502) from exc
    if len(data) > limit:
        raise Problem("Download exceeds the conversion size limit.", 413)
    return data


def catalog(identifier):
    raw = fetch(BASE + "search.json?NOAAStudyId=" + identifier)
    try:
        studies = json.loads(raw, use_decimal=True)["study"] if raw else []
        study = next((s for s in studies if str(s["NOAAStudyId"]) == identifier), None)
        if not study:
            raise Problem(f"NOAA has no study with ID {identifier}.", 404)
        files = []
        for site in study.get("site") or []:
            for table in site.get("paleoData") or []:
                for item in table.get("dataFile") or []:
                    files.append(dict(id=str(len(files) + 1), site=site.get("siteName"),
                                      tableId=table.get("NOAADataTableId"), name=table.get("dataTableName"),
                                      timeUnit=table.get("timeUnit"),
                                      description=item.get("linkText") or item.get("urlDescription"),
                                      source=item.get("fileUrl"), variables=item.get("variables") or []))
        info = dict(id=identifier, name=study["studyName"], doi=study.get("doi"),
                    investigators=study.get("investigators"), source=BASE + identifier)
        return info, files
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        raise Problem("NOAA returned unreadable study metadata. Please retry later.", 502) from exc


def table(lines, delimiter, missing, types):
    reader = csv.reader(lines, delimiter=delimiter, strict=True)
    try:
        numeric_missing = {Decimal(token) for token in missing if NUMBER.fullmatch(token)}
        columns = next(reader, [])
        if not columns or any(not c.strip() for c in columns) or len(set(columns)) != len(columns):
            raise Problem("The table requires unique, non-empty column names.")
        rows = []
        for fields in reader:
            if not fields:
                continue
            if len(fields) != len(columns):
                raise Problem(f"Table line {reader.line_num} has {len(fields)} fields. Expected {len(columns)}.")
            row = {}
            for column, field in zip(columns, fields):
                token = field.strip()
                if token.casefold() in missing:
                    value = None
                elif types.get(column) != "character" and NUMBER.fullmatch(token):
                    value = Decimal(token)
                    if value in numeric_missing:
                        value = None
                else:
                    value = field
                row[column] = value
            rows.append(row)
            if len(rows) * len(columns) > 500_000:
                raise Problem("Table exceeds the 500,000-cell conversion limit.", 413)
    except (csv.Error, ArithmeticError) as exc:
        raise Problem(f"Invalid table near line {reader.line_num}.") from exc
    if not rows:
        raise Problem("The table contains no measurement rows.")
    return dict(columns=columns, rowCount=len(rows), rows=rows)


def missing_tokens(lines):
    tokens = {"", "na", "n/a", "nan", "#n/a", "null"}
    for line in lines:
        match = re.match(r"^#\s*Missing[_ ]Values?\s*:\s*(.*?)\s*$", line, re.I)
        if match:
            tokens.update(v.strip().casefold() for v in re.split("[,;]", match[1]))
    return tokens


def parse(raw, extension, variables):
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = raw.decode("latin-1")
    if "\x00" in content:
        raise Problem("Binary text encoding is unsupported.")
    types = {v.get("cvShortName"): str(v.get("cvFormat")).lower() for v in variables}
    lines = content.splitlines()
    markers = [i for i, line in enumerate(lines) if re.fullmatch(r"#\s*Data\s*:?\s*", line, re.I)]
    if len(markers) > 1:
        raise Problem("Multiple Data sections in one file are unsupported.")
    if markers:
        section = lines[markers[0]+1:]
        data = [line for line in section if line.strip() and not line.startswith("#")]
        for line in lines[:markers[0]]:
            if line.startswith("##"):
                parts = line[2:].split(None, 1)
                if len(parts) == 2 and re.search(r",\s*C\s*,?\s*$", parts[1], re.I):
                    types[parts[0]] = "character"
        if not data:
            raise Problem("The NOAA Data section is empty.")
        delimiter = "\t" if "\t" in data[0] else ","
        if delimiter not in data[0] and data[0] not in types:
            raise Problem("Unrecognised data header or delimiter.")
        converted = table(data, delimiter, missing_tokens(section), types)
        chronology = []
        for i, line in enumerate(lines[:markers[0]]):
            if re.fullmatch(r"#\s*Chronology_Table:\s*", line, re.I):
                group = []
                for entry in lines[i+1:]:
                    if not entry.startswith("#") or "\t" not in entry:
                        break
                    group.append(entry[1:].removeprefix(" "))
                if group:
                    chronology.append(table(group, "\t", missing_tokens(lines[max(0,i-3):i]), {}))
        if chronology:
            converted["chronology"] = chronology
        return converted
    if extension in {".csv", ".tsv"}:
        return table(io.StringIO(content, newline=""), "," if extension == ".csv" else "\t",
                     missing_tokens([]), types)
    raise Problem("Text file has no identifiable NOAA Data section.")


def convert(item, budget):
    result = {k: v for k, v in item.items() if k != "variables"}
    try:
        url = item["source"] or ""
        if not approved(url):
            raise Problem("This resource has no supported NOAA HTTPS download URL.")
        ext = PurePosixPath(urlsplit(url).path).suffix.lower()
        if ext not in {".txt", ".csv", ".tsv"}:
            raise Problem(f"Unsupported file format ({ext or 'unknown'}).")
        if budget[0] <= 0:
            raise Problem("Study download limit reached. Use the individual dataset endpoint.", 413)
        raw = fetch(url, min(FILE_LIMIT, budget[0]))
        budget[0] -= len(raw)
        result.update(parse(raw, ext, item["variables"]), status="ok")
        result["variables"] = item["variables"]
    except Problem as exc:
        result.update(status="error", error=str(exc), httpStatus=exc.status)
    return result
