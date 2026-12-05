"""Read the amendment map out of an amending decree.

Each item of Điều 1 in 70/2025/NĐ-CP names the articles of 123/2020/NĐ-CP it changes before the quoted
replacement text, for example "6. Sửa đổi, bổ sung khoản 1, khoản 2 ... Điều 9 như sau:". The parser reads
only that lead-in. Kinds:

- `replace_article`: the whole article is rewritten. The old text stops applying on the effective date.
- `insert_article`: a new article such as Điều 22a exists only in the amending text.
- `partial`: some clauses or points change. The old article stays in force and every answer that cites it
  also shows the amending provision.
- `wording`: a phrase is replaced across listed articles (Khoản 3 Điều 2 of 70/2025).
- `repeal_article` and `repeal_part`: Khoản 4 Điều 2 of 70/2025.

The release audit checks that every target article exists and that the item count matches the catalogue.
"""

import re
from dataclasses import dataclass
from datetime import date

from vifin.rag.parse import ParsedDocument

ARTICLE_REF = re.compile(r"Điều\s+(\d+[a-z]?)")
WHOLE = re.compile(r"^(?:Sửa đổi tên Điều \d+ và s|S)ửa đổi, bổ sung Điều (\d+) như sau")
INSERT = re.compile(r"^Bổ sung (Điều \d+[a-z](?:\s+và\s+Điều \d+[a-z])*) vào sau Điều \d+")


@dataclass(frozen=True)
class Amendment:
    source_doc: str
    source_provision: str
    target_doc: str
    target_article: str
    kind: str
    effective_from: date


def lead_in(document: ParsedDocument, provision_id: str) -> str:
    provision = document.provision(provision_id)
    text = document.text[provision.start:provision.end]
    text = text.split("“", 1)[0]
    text = text.split("như sau", 1)[0] + ("như sau" if "như sau" in text else "")
    return re.sub(r"^\d+\.\s*", "", text.split("\n", 1)[0]).strip()


def amendment_map(
    document: ParsedDocument, target_doc: str, effective_from: date
) -> tuple[list[Amendment], int]:
    """Return the amendments and the number of items read from Điều 1."""
    records: list[Amendment] = []

    def add(provision_id: str, article: str, kind: str) -> None:
        records.append(Amendment(document.key, provision_id, target_doc, article, kind, effective_from))

    items = document.children(document.article("1"))
    for item in items:
        head = lead_in(document, item.id)
        if match := INSERT.match(head):
            for article in ARTICLE_REF.findall(match.group(1)):
                add(item.id, article, "insert_article")
        elif match := WHOLE.match(head):
            add(item.id, match.group(1), "replace_article")
        else:
            for article in dict.fromkeys(ARTICLE_REF.findall(head)):
                add(item.id, article, "partial")

    second = document.article("2")
    for clause in document.children(second) if second else []:
        text = document.text[clause.start:clause.end]
        if "Thay thế cụm từ" in text:
            for article in dict.fromkeys(ARTICLE_REF.findall(text.split("tại", 1)[-1])):
                add(clause.id, article, "wording")
        elif text.split(". ", 1)[-1].startswith("Bãi bỏ"):
            body = text.split("Bãi bỏ", 1)[1]
            for part in body.split(";"):
                part = part.strip(" .")
                refs = ARTICLE_REF.findall(part)
                if not refs:
                    continue
                kind = "repeal_article" if part.startswith("Điều") else "repeal_part"
                add(clause.id, refs[-1], kind)
    return records, len(items)
