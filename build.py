"""Gera o index.html final a partir do template, das regras e dos dados.

Uso (na pasta do projeto):
    python build.py              confere os dados, roda os testes e grava index.html
    python build.py --verificar  só confere: falha se o index.html estiver desatualizado

O que ele faz:
  1. Lê dados/bundle.json e confere a consistência (letras, documentos,
     códigos únicos, faixas em ordem, nenhum travessão nos textos).
  2. Roda os testes de testes/ com o Node, se o Node estiver instalado.
  3. Troca no template.html os marcadores __MIDIA_CSS_PLACEHOLDER__ (fontes e
     banner, de src/midia.css), __CALCULO_JS_PLACEHOLDER__ (src/calculo.js)
     e __BUNDLE_JSON_PLACEHOLDER__ (dados).

Edite sempre template.html (layout e textos), src/calculo.js (regras) ou
dados/bundle.json (catálogo e tabelas, de preferência pelo
scripts/corrigir_bundle.py). Nunca edite o index.html direto.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
TRAVESSAO = "—"
TIERS = ["MICRO", "PEQUENO", "MEDIO", "GRANDE", "EXTRAORDINARIO"]
TIPOS = {"especifico", "generico_I", "generico_II", "fixo"}
# Vãos da própria norma, conhecidos e documentados no CONTEXTO.md.
VAOS_ACEITOS = {"64.96.499", "56.90.800"}


def validar(d):
    erros = []
    for chave in ("anexoB", "anexoA", "docLabels", "catalogo", "meta", "ufrpb", "parametros"):
        if chave not in d:
            erros.append(f"falta a chave '{chave}' no bundle")
    if erros:
        return erros
    letras, docs = d["anexoB"], d["docLabels"]
    unificados = {"LP_LI", "LP_LI_LO", "LOC"}
    for k in docs:
        if k not in unificados and not any(k in linha for linha in letras.values()):
            erros.append(f"documento {k} não aparece em nenhuma letra do Anexo B")
    vistos = set()
    for a in d["catalogo"]:
        cod = a.get("codigo") or ""
        if not cod or cod.startswith("idx"):
            erros.append(f"código provisório ou vazio: {a.get('nome')}")
        if cod in vistos:
            erros.append(f"código repetido: {cod}")
        vistos.add(cod)
        if not (a.get("nome") or "").strip():
            erros.append(f"{cod}: nome vazio")
        if a.get("tipo_criterio") not in TIPOS:
            erros.append(f"{cod}: tipo_criterio desconhecido {a.get('tipo_criterio')}")
        if a.get("tipo_criterio") == "fixo" and a.get("valor_fixo") is None:
            erros.append(f"{cod}: atividade fixa sem valor_fixo")
        faixas = a.get("faixas") or []
        if a.get("tipo_criterio") != "fixo" and not faixas:
            erros.append(f"{cod}: sem faixas")
        ordem = [TIERS.index(f["tier"]) for f in faixas if f.get("tier") in TIERS]
        if len(ordem) != len(faixas) or ordem != sorted(ordem):
            erros.append(f"{cod}: portes fora de ordem ou inválidos")
        for f in faixas:
            if f.get("letra") and f["letra"] not in letras:
                erros.append(f"{cod}: letra {f['letra']} não existe no Anexo B")
            for k in (f.get("formula") or {}):
                if k not in docs:
                    erros.append(f"{cod}: fórmula usa documento desconhecido {k}")
            if f.get("licenca_indicada") and f["licenca_indicada"] not in docs:
                erros.append(f"{cod}: licença indicada desconhecida {f['licenca_indicada']}")
        # faixas simples devem encostar umas nas outras (máximo de uma = mínimo da seguinte)
        simples = [f for f in faixas if not f.get("faixa_dupla") and (f.get("min") is not None or f.get("max") is not None)]
        if a.get("tipo_criterio") == "especifico" and cod not in VAOS_ACEITOS:
            for f1, f2 in zip(simples, simples[1:]):
                if f1.get("max") is not None and f2.get("min") is not None and f1["max"] != f2["min"]:
                    erros.append(f"{cod}: vão entre {f1['tier']} (até {f1['max']}) e {f2['tier']} (de {f2['min']})")
        for campo in ("nome", "obs", "unidade", "grupo", "subgrupo", "aviso_juridico"):
            if TRAVESSAO in (a.get(campo) or ""):
                erros.append(f"{cod}: travessão no campo {campo}")
    textos = json.dumps({k: d[k] for k in ("docLabels", "meta", "parametros")}, ensure_ascii=False)
    if TRAVESSAO in textos:
        erros.append("travessão em docLabels, meta ou parametros")
    if not d["ufrpb"].get("valores"):
        erros.append("tabela de UFRPB vazia")
    return erros


def rodar_testes():
    node = shutil.which("node")
    if not node:
        print("aviso: Node não encontrado, testes não rodados")
        return True
    arquivos = sorted(str(p.relative_to(BASE)) for p in (BASE / "testes").glob("*.test.js"))
    r = subprocess.run([node, "--test", "--test-reporter=tap", *arquivos], cwd=BASE,
                       capture_output=True, text=True, encoding="utf-8")
    resumo = [l.strip() for l in r.stdout.splitlines() if l.startswith(("# pass", "# fail"))]
    print("testes:", " | ".join(resumo) or "sem resumo")
    if r.returncode != 0:
        print(r.stdout[-4000:], r.stderr[-2000:], sep="\n")
    return r.returncode == 0


def gerar(d):
    tpl = (BASE / "template.html").read_text(encoding="utf-8")
    calculo = (BASE / "src" / "calculo.js").read_text(encoding="utf-8")
    midia = (BASE / "src" / "midia.css").read_text(encoding="utf-8")
    for m in ("__MIDIA_CSS_PLACEHOLDER__", "__CALCULO_JS_PLACEHOLDER__", "__BUNDLE_JSON_PLACEHOLDER__"):
        if tpl.count(m) != 1:
            raise SystemExit(f"erro: o template precisa ter exatamente um marcador {m}")
    if "</script" in calculo.lower():
        raise SystemExit("erro: src/calculo.js não pode conter </script")
    if TRAVESSAO in tpl:
        raise SystemExit("erro: template.html tem travessão")
    if "·" in tpl:
        raise SystemExit("erro: template.html usa ponto médio como separador")
    # "</" vira "<\/" para nenhum texto dos dados fechar o <script> por engano
    compacto = json.dumps(d, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return tpl.replace("__MIDIA_CSS_PLACEHOLDER__", midia.strip()).replace("__CALCULO_JS_PLACEHOLDER__", calculo.strip()).replace("__BUNDLE_JSON_PLACEHOLDER__", compacto)


def main():
    verificar = "--verificar" in sys.argv
    d = json.loads((BASE / "dados" / "bundle.json").read_text(encoding="utf-8"))
    erros = validar(d)
    if erros:
        print(f"{len(erros)} problema(s) nos dados:")
        for e in erros:
            print(" -", e)
        sys.exit(1)
    print(f"dados conferidos: {len(d['catalogo'])} atividades, versão {d['meta']['versao']}")
    if not rodar_testes():
        sys.exit(1)
    saida = gerar(d)
    destino = BASE / "index.html"
    if verificar:
        atual = destino.read_text(encoding="utf-8") if destino.exists() else ""
        if atual != saida:
            print("erro: index.html desatualizado. Rode 'python build.py' e suba o resultado.")
            sys.exit(1)
        print("index.html em dia")
        return
    with open(destino, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(saida)
    print(f"index.html gerado: {len(saida.encode('utf-8')):,} bytes")


if __name__ == "__main__":
    main()
