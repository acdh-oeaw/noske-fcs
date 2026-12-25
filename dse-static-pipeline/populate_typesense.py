import argparse
import glob
import html
import os
import re
from urllib.parse import urlparse

import typesense
import yaml
from tqdm import tqdm

TYPESENSE_API_KEY = "xyz"
TYPESENSE_TIMEOUT = "120"
TYPESENSE_HOST = "localhost"
TYPESENSE_PORT = "8108"
TYPESENSE_PROTOCOL = "http"
client = typesense.Client(
    {
        "nodes": [
            {
                "host": TYPESENSE_HOST,
                "port": TYPESENSE_PORT,
                "protocol": TYPESENSE_PROTOCOL,
            }
        ],
        "api_key": TYPESENSE_API_KEY,
        "connection_timeout_seconds": int(TYPESENSE_TIMEOUT),
    }
)


current_schema = {
    "name": "united_corpora",
    "enable_nested_fields": False,
    "metadata": {
        "owners": ["Peter Andorfer"],
        "description": "Used by https://github.com/acdh-oeaw/noske-fcs",
        "service_ids": [24979],
    },
    "fields": [
        {"name": "project_id", "type": "string", "sort": True},
        {"name": "project_title", "type": "string", "sort": True, "facet": True},
        {"name": "project_url", "type": "string", "sort": True},
        {"name": "doc_id", "type": "string", "sort": True},
        {"name": "doc_url", "type": "string", "sort": True},
        {"name": "doc_title", "type": "string", "sort": True, "facet": True},
        {"name": "doc_lang", "type": "string", "facet": True},
        {"name": "doc_text", "type": "string"},
        {
            "name": "embedding",
            "type": "float[]",
            "embed": {
                "from": ["doc_text"],
                "model_config": {"model_name": "ts/multilingual-e5-base"},
            },
        },
    ],
}


VERTICALS_DIR = os.path.join("dse-static-pipeline", "data")
VERTICALS_MD = glob.glob(f"{VERTICALS_DIR}/*.yml")
md = {}
for x in VERTICALS_MD:
    with open(x, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    project_id = next(iter(data))
    try:
        title = data[project_id]["title"]["de"]
    except KeyError:
        title = data[project_id]["title"]["en"]

    md[project_id] = {
        "title": title,
        "id": project_id,
        "landing_page": data[project_id]["landingPageURI"],
    }

VERTICALS = glob.glob(f"{VERTICALS_DIR}/*.vrt")
BATCH_SIZE = 500

ATTR_RE = re.compile(r'(\w+)="([^"]*)"')


def parse_attrs(tag_line):
    return {k: html.unescape(v) for k, v in ATTR_RE.findall(tag_line)}


def chapter_doc_id(uri, seen):
    path = urlparse(uri).path.rstrip("/")
    stem, ext = os.path.splitext(path.split("/")[-1])
    # some uris end in generic segments (e.g. .../o:hsa.letter.2452/TEI_SOURCE)
    if not stem or not ext or stem in seen:
        stem = re.sub(r"[^\w.-]+", "_", path.strip("/"))
    # ":" breaks typesense's vector_query `id:` lookup
    stem = stem.replace(":", "_")
    seen.add(stem)
    return stem


def vertical_to_typesense_doc(vertical_file, progress=None):
    """Yield one typesense document per sentence (<s>) in a vertical file.

    If given, `progress` (a tqdm bar) is advanced by the number of bytes read.
    """
    project_id = os.path.splitext(os.path.basename(vertical_file))[0]
    project = md.get(project_id, {})
    project_title = project.get("title", project_id)
    project_url = project.get("landing_page", "")
    seen_chapters = set()
    chapter = None
    sent_nr = 0
    tokens = None
    glue = False

    with open(vertical_file, "rb") as f:
        for raw in f:
            if progress is not None:
                progress.update(len(raw))
            line = raw.decode("utf-8").rstrip("\r\n")
            if "\t" in line:
                if tokens is not None:
                    word = html.unescape(line.split("\t", 1)[0])
                    if tokens and not glue:
                        tokens.append(" ")
                    tokens.append(word)
                    glue = False
            elif line.startswith("<doc"):
                project_url = project_url or parse_attrs(line).get(
                    "LandingPageURI", ""
                )
            elif line.startswith("<chapter"):
                attrs = parse_attrs(line)
                uri = attrs.get("uri", "")
                chapter = {
                    "doc_id": chapter_doc_id(uri, seen_chapters),
                    "doc_url": uri,
                    "doc_title": attrs.get("title", ""),
                    "doc_lang": attrs.get("lang", ""),
                }
                sent_nr = 0
            elif line.startswith("</chapter"):
                chapter = None
            elif line == "<s>" or line.startswith("<s "):
                tokens = []
                glue = False
            elif line == "<g/>":
                glue = True
            elif line.startswith("</s"):
                text = "".join(tokens or []).strip()
                tokens = None
                if chapter is None or not text:
                    continue
                sent_nr += 1
                doc_id = f"{chapter['doc_id']}__{sent_nr:05}"
                yield {
                    "id": f"{project_id}__{doc_id}",
                    "project_id": project_id,
                    "project_title": project_title,
                    "project_url": project_url,
                    "doc_id": doc_id,
                    "doc_url": chapter["doc_url"],
                    "doc_title": chapter["doc_title"],
                    "doc_lang": chapter["doc_lang"],
                    "doc_text": text,
                }


def import_batch(batch):
    results = client.collections[current_schema["name"]].documents.import_(
        batch, {"action": "upsert"}
    )
    failed = [r for r in results if not r.get("success")]
    for r in failed[:5]:
        print(f"  import error: {r}")
    return len(batch) - len(failed)


def parse_args():
    available = sorted(os.path.splitext(os.path.basename(x))[0] for x in VERTICALS)
    parser = argparse.ArgumentParser(
        description="Index vertical files sentence-wise into typesense."
    )
    parser.add_argument(
        "vertical_ids",
        nargs="*",
        metavar="VERTICAL_ID",
        help=f"id(s) of vertical(s) to index, e.g. amp. Available: {', '.join(available)}. "
        "If omitted, the collection is recreated and all verticals are indexed.",
    )
    args = parser.parse_args()
    unknown = set(args.vertical_ids) - set(available)
    if unknown:
        parser.error(f"unknown vertical id(s): {', '.join(sorted(unknown))}")
    return args


if __name__ == "__main__":
    args = parse_args()
    collection_name = current_schema["name"]

    if args.vertical_ids:
        verticals = [
            os.path.join(VERTICALS_DIR, f"{vid}.vrt") for vid in args.vertical_ids
        ]
        try:
            client.collections[collection_name].retrieve()
        except typesense.exceptions.ObjectNotFound:
            client.collections.create(current_schema)
        for vid in args.vertical_ids:
            client.collections[collection_name].documents.delete(
                {"filter_by": f"project_id:={vid}"}
            )
    else:
        verticals = sorted(VERTICALS)
        try:
            client.collections[collection_name].delete()
        except typesense.exceptions.ObjectNotFound:
            pass
        client.collections.create(current_schema)

    for x in verticals:
        vertical_id = os.path.split(x)[-1]
        batch = []
        imported = 0
        with tqdm(
            total=os.path.getsize(x),
            unit="B",
            unit_scale=True,
            desc=vertical_id,
        ) as progress:
            for doc in vertical_to_typesense_doc(x, progress):
                batch.append(doc)
                if len(batch) >= BATCH_SIZE:
                    imported += import_batch(batch)
                    batch = []
                    progress.set_postfix(sentences=imported)
            if batch:
                imported += import_batch(batch)
            progress.set_postfix(sentences=imported)
        print(f"  imported {imported} sentences from {vertical_id}")
