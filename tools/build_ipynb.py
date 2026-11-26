import json, re, sys
src, dst = sys.argv[1], sys.argv[2]
cells, cur, kind = [], [], None
def flush():
    if cur and "".join(cur).strip():
        body = "".join(cur).rstrip("\n")
        if kind == "md":
            body = "\n".join(l[2:] if l.startswith("# ") else l.lstrip("#") for l in body.split("\n"))
            cells.append({"cell_type":"markdown","metadata":{},"source":body.splitlines(True)})
        else:
            cells.append({"cell_type":"code","metadata":{},"execution_count":None,"outputs":[],"source":body.splitlines(True)})
for line in open(src):
    if line.startswith("# %%"):
        flush(); cur = []; kind = "md" if "[markdown]" in line else "code"
    else: cur.append(line)
flush()
json.dump({"cells":cells,"metadata":{"kernelspec":{"name":"python3","display_name":"Python 3"}},"nbformat":4,"nbformat_minor":5}, open(dst,"w"), indent=1)
print(len(cells),"cells")
