"""Genera fig_arquitectura.png y fig_modelo.png (Graphviz) a partir del esquema real de sbd_lab2."""
import collections, os, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
def q(sql):
    p = subprocess.run(['mysql', '-uroot', '-N', '-B', 'sbd_lab2', '-e', sql], capture_output=True, text=True)
    return [l.split('\t') for l in p.stdout.rstrip('\n').split('\n') if l]
cols = q("select table_name,column_name,column_type,is_nullable,column_key,extra from information_schema.columns where table_schema='sbd_lab2' order by table_name,ordinal_position")
fks = q("select table_name,column_name,referenced_table_name from information_schema.key_column_usage where table_schema='sbd_lab2' and referenced_table_name is not null")
T = collections.OrderedDict()
for t, c, ty, n, k, e in cols: T.setdefault(t, []).append((c, ty, n, k, e))
fkset = {(t, c) for t, c, _ in fks}
def tbl(t, hdr):
    rows = f'<TR><TD COLSPAN="2" BGCOLOR="{hdr}"><FONT COLOR="white"><B>{t}</B></FONT></TD></TR>'
    for c, ty, n, k, e in T[t]:
        tag = ','.join(x for x, ok in (('PK', k == 'PRI'), ('FK', (t, c) in fkset), ('UQ', k == 'UNI')) if ok)
        ty = ty.upper().replace('INT(11)', 'INT').replace("'", '').replace(',', ', ')
        ty = ty if len(ty) < 30 else ty[:28] + '…'
        rows += f'<TR><TD ALIGN="LEFT">{"<B>"+c+"</B>" if "PK" in tag else c}</TD><TD ALIGN="LEFT"><FONT POINT-SIZE="10">{ty}{"" if n=="YES" else " NN"} {tag}</FONT></TD></TR>'
    return f'<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="2">{rows}</TABLE>>'
s = 'digraph G { rankdir=TB; nodesep=0.25; ranksep=0.5; node[shape=plaintext fontname="Helvetica" fontsize=11]; edge[fontname="Helvetica" fontsize=7 color="#444444"];\n'
for t in [x for x in T if not x.startswith('etl_')]:
    s += f'"{t}" [label={tbl(t, "#1F4E79")}];\n'
for t, c, rt in fks:
    nullable = [x for x in T[t] if x[0] == c][0][2] == 'YES'
    s += f'"{t}" -> "{rt}" [dir=both arrowtail=crow arrowhead={"teeodot" if nullable else "teetee"} label="{c}"];\n'
s += '}'
open(os.path.join(HERE, 'fig_modelo.dot'), 'w').write(s)
subprocess.run(['dot', '-Tpng', '-Gdpi=200', os.path.join(HERE, 'fig_modelo.dot'), '-o', os.path.join(HERE, 'fig_modelo.png')], check=True)

arq = '''digraph A { rankdir=TB; nodesep=0.25; ranksep=0.45;
node[shape=box style="rounded,filled" fontname="Helvetica" fontsize=12 margin="0.1,0.06"]; edge[fontname="Helvetica" fontsize=10 color="#444444"];
csv [label="CSV\\ntickets.csv\\n30 810 filas" fillcolor="#FFF2CC"];
json [label="JSON\\nequipos_\\ndesarrolladores.json" fillcolor="#FFF2CC"];
api [label="API GitHub REST\\n/orgs/pallets/repos\\n16 repositorios" fillcolor="#FFF2CC"];
ex [label="1. EXTRACT\\nlectura + reintentos\\n(snapshot de respaldo)" fillcolor="#DDEBF7"];
tr [label="2. TRANSFORM\\nlimpieza · duplicados\\nintegridad referencial" fillcolor="#DDEBF7"];
ld [label="3. LOAD\\nBEGIN · COMMIT\\nROLLBACK" fillcolor="#DDEBF7"];
qr [label="Cuarentena\\nde rechazos\\n(CSV + etl_rechazo)" fillcolor="#F8CBAD"];
db [label="MySQL 8.0\\nsbd_lab2\\n5 tablas + 2 de control" shape=cylinder fillcolor="#E2EFDA"];
ap [label="API REST FastAPI\\n7 endpoints\\nconsultas parametrizadas" fillcolor="#FCE4D6"];
cl [label="Clientes\\nPostman · pytest\\nSwagger UI" fillcolor="#EDEDED"];
{rank=same; csv; json; api;} {rank=same; ex; tr; ld;} {rank=same; qr; db; ap;}
csv -> ex; json -> ex; api -> ex; ex -> tr; tr -> ld; tr -> qr [style=dashed]; ld -> db; db -> ap [dir=both label=" SQL "]; ap -> cl [dir=both label=" HTTP/JSON "];
}'''
open(os.path.join(HERE, 'fig_arquitectura.dot'), 'w').write(arq)
subprocess.run(['dot', '-Tpng', '-Gdpi=200', os.path.join(HERE, 'fig_arquitectura.dot'), '-o', os.path.join(HERE, 'fig_arquitectura.png')], check=True)
from PIL import Image
for f in ('fig_modelo', 'fig_arquitectura'): print(f, Image.open(os.path.join(HERE, f + '.png')).size)
