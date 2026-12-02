"""OCR lines, constrained row labels, and typed receipt assembly."""
import argparse
import csv
import io
import json
import re
import subprocess
import unicodedata
import urllib.request
from pathlib import Path

LABELS=("I","T","X")
GRAMMAR='root ::= "I" | "T" | "X"'
def prompt(line):
    return "Receipt row: I=item, T=final payable total, X=other.\n"+line.strip()+"\nLabel:"

def ocr(path):
    result=subprocess.run(["tesseract",str(path),"stdout","-l","vie+eng","--psm","6","tsv"],
                          capture_output=True,check=True,timeout=45)
    lines={}
    for r in csv.DictReader(io.StringIO(result.stdout.decode("utf-8")),delimiter="\t",quoting=csv.QUOTE_NONE):
        if r["level"]!="5" or not r["text"].strip():continue
        key=tuple(r[k] for k in ("block_num","par_num","line_num"))
        lines.setdefault(key,[]).append(r["text"].strip())
    return [" ".join(words) for words in lines.values()]

def parse_money(s):
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+|\d+",s):
        return int(s.replace(".","").replace(",",""))
    return None

def unpack(line):
    words=line.split()
    if len(words)<4:return None
    qty,price,amount=map(parse_money,words[-3:])
    if qty is None or not 1<=qty<=999 or price is None or amount is None:return None
    name=" ".join(words[:-3]).strip(" |")
    if not name:return None
    return dict(name=name,quantity=qty,unit_price=price,line_total=amount)

def fold(s):
    return "".join(c for c in unicodedata.normalize("NFD",s.lower().replace("đ","d")) if not unicodedata.combining(c))

def rule(line):
    if unpack(line):return "I"
    if re.search(r"\b(tong cong|tong tien|phai thanh toan)\b",fold(line)):return "T"
    return "X"

def local_role(line,server):
    payload={"prompt":prompt(line),"n_predict":1,"temperature":0,"grammar":GRAMMAR,"cache_prompt":True}
    req=urllib.request.Request(server.rstrip("/")+"/completion",data=json.dumps(payload).encode(),
                               headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=30) as response:
        label=json.load(response)["content"].strip()
    if label not in LABELS:raise ValueError(f"Invalid constrained label: {label!r}")
    return label

def assemble(lines,labels):
    if len(lines)!=len(labels):raise ValueError("Every OCR row needs a role")
    items=[]; totals=[]; flags=[]
    for i,(line,tag) in enumerate(zip(lines,labels)):
        if tag not in LABELS:raise ValueError("Invalid row role")
        if tag=="I":
            item=unpack(line)
            if item is None:flags.append(f"Unreadable item on OCR row {i+1}");continue
            items.append(item)
            if item["quantity"]*item["unit_price"]!=item["line_total"]:flags.append(f"Item arithmetic mismatch on OCR row {i+1}")
        elif tag=="T":
            tokens=line.split()
            amount=parse_money(tokens[-1]) if tokens else None
            totals.append(amount)
    total=totals[0] if len(totals)==1 else None
    if not items:flags.append("No readable line items")
    if total is None:flags.append("Missing or ambiguous total")
    if total is not None and sum(x["line_total"] for x in items)!=total:flags.append("Line items do not sum to the printed total")
    return {"currency":"VND","items":items,"total":total},flags

def main():
    p=argparse.ArgumentParser();p.add_argument("image",type=Path)
    p.add_argument("--server",default="http://127.0.0.1:8080");p.add_argument("--rules",action="store_true")
    a=p.parse_args();lines=ocr(a.image)
    labels=[rule(s) if a.rules else local_role(s,a.server) for s in lines]
    receipt,flags=assemble(lines,labels)
    print(json.dumps({"receipt":receipt,"review_flags":flags},ensure_ascii=False,indent=2))
if __name__=="__main__":main()
