/* Regras de cálculo do Simulador de Taxas da SUDEMA (NA-101, 5ª edição).
 *
 * Funções puras, sem acesso à página: recebem dados e devolvem resultados.
 * O mesmo arquivo roda no navegador (embutido no index.html pelo build.py,
 * exposto como window.Calculo) e no Node, para os testes em testes/.
 */
(function (raiz, fabrica) {
  if (typeof module === "object" && module.exports) module.exports = fabrica();
  else raiz.Calculo = fabrica();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var TIERS = ["MICRO", "PEQUENO", "MEDIO", "GRANDE", "EXTRAORDINARIO"];
  var TIER_LABEL = { MICRO: "Micro", PEQUENO: "Pequeno", MEDIO: "Médio", GRANDE: "Grande", EXTRAORDINARIO: "Extraordinário" };
  var UNIFICADOS = ["LP_LI", "LP_LI_LO", "LOC"];

  /* ---------- texto e números ---------- */

  function normaliza(s) {
    return (s == null ? "" : String(s)).toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  }

  function escapeHtml(s) {
    return (s == null ? "" : String(s)).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  /* Lê número escrito do jeito brasileiro ("1.234,56", "74,08", "2.000")
     ou do jeito do teclado numérico ("74.08"). Devolve NaN se vazio. */
  function parseNumeroBR(s) {
    if (typeof s === "number") return s;
    s = (s == null ? "" : String(s)).trim().replace(/\s|R\$/g, "");
    if (!s) return NaN;
    if (s.indexOf(",") >= 0) s = s.replace(/\./g, "").replace(",", ".");
    else if (/^\d{1,3}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");
    if (!/^-?\d*\.?\d+$/.test(s)) return NaN;
    return parseFloat(s);
  }

  function arred(v, casas) {
    var f = Math.pow(10, casas == null ? 2 : casas);
    return Math.round((v + Number.EPSILON) * f) / f;
  }

  /* ---------- UFRPB ---------- */

  /* Valor da UFRPB do mês da data (ou do último mês conhecido antes dela). */
  function ufrpbDoMes(tabela, data) {
    var chaves = Object.keys(tabela.valores).sort();
    var alvo = data.getFullYear() + "-" + String(data.getMonth() + 1).padStart(2, "0");
    var escolhida = null;
    for (var i = 0; i < chaves.length; i++) if (chaves[i] <= alvo) escolhida = chaves[i];
    if (!escolhida) escolhida = chaves[0];
    return {
      mes: escolhida,
      valor: tabela.valores[escolhida],
      exato: escolhida === alvo,
      verificado: (tabela.nao_verificados || []).indexOf(escolhida) < 0,
    };
  }

  /* ---------- busca ---------- */

  function soDigitos(s) { return (s || "").replace(/\D/g, ""); }

  function codigosDe(a) {
    var lista = [a.codigo].concat(a.codigos_alt || []);
    (a.codigos_rotulados || []).forEach(function (r) { if (r.codigo) lista.push(r.codigo); });
    return lista.filter(Boolean);
  }

  /* Busca por palavras (em qualquer ordem, sem acento) ou por código
     (com ou sem pontos). Devolve {itens, total}, já ordenados por relevância. */
  function buscar(catalogo, consulta, limite) {
    limite = limite || 60;
    var q = normaliza(consulta).trim();
    if (!q) {
      var todos = catalogo.slice().sort(function (x, y) {
        return x.grupo.localeCompare(y.grupo, "pt-BR") || x.nome.localeCompare(y.nome, "pt-BR");
      });
      return { itens: todos.slice(0, limite), total: todos.length };
    }
    var dig = soDigitos(q);
    var pareceCodigo = /^[\d.\s]+$/.test(q) && dig.length >= 2;
    var palavras = q.split(/\s+/).filter(Boolean);
    var achados = [];
    catalogo.forEach(function (a) {
      var nota = null;
      if (pareceCodigo) {
        codigosDe(a).forEach(function (c) {
          var cd = soDigitos(c);
          var n = cd === dig ? 0 : cd.indexOf(dig) === 0 ? 1 : cd.indexOf(dig) > 0 ? 3 : null;
          if (n != null && (nota == null || n < nota)) nota = n;
        });
      }
      var alvo = normaliza(a.nome + " " + (a.subgrupo || "") + " " + a.grupo);
      var nome = normaliza(a.nome);
      if (palavras.every(function (p) { return alvo.indexOf(p) >= 0; })) {
        var n2 = nome.indexOf(q) === 0 ? 2 : nome.indexOf(q) >= 0 ? 4 : palavras.every(function (p) { return nome.indexOf(p) >= 0; }) ? 5 : 6;
        if (nota == null || n2 < nota) nota = n2;
      }
      if (nota != null) achados.push({ a: a, nota: nota });
    });
    achados.sort(function (x, y) { return x.nota - y.nota || x.a.nome.localeCompare(y.a.nome, "pt-BR"); });
    return { itens: achados.slice(0, limite).map(function (x) { return x.a; }), total: achados.length };
  }

  /* ---------- porte ---------- */

  function dentro(v, min, max, fechadoEsq) {
    if (fechadoEsq) return (min == null || v >= min) && (max == null || v < max);
    return (min == null || v > min) && (max == null || v <= max);
  }

  function unidadesSeparadas(unidade) {
    if (!unidade) return [];
    return unidade.split(/\s*\|\s*/).map(function (s) { return s.trim(); }).filter(Boolean);
  }

  /* Situação de um valor diante das faixas de um critério:
     {indice, situacao: "ok" | "abaixo" | "acima" | "lacuna"} */
  function localizar(faixasMinMax, v, fechadoEsq) {
    for (var i = 0; i < faixasMinMax.length; i++) {
      if (dentro(v, faixasMinMax[i][0], faixasMinMax[i][1], fechadoEsq)) return { indice: i, situacao: "ok" };
    }
    var primeiro = faixasMinMax[0], ultimo = faixasMinMax[faixasMinMax.length - 1];
    if (primeiro[0] != null && (fechadoEsq ? v < primeiro[0] : v <= primeiro[0])) return { indice: -1, situacao: "abaixo" };
    if (ultimo[1] != null && (fechadoEsq ? v >= ultimo[1] : v > ultimo[1])) return { indice: -1, situacao: "acima" };
    return { indice: -1, situacao: "lacuna" };
  }

  /* Porte de atividade com critério próprio (Anexo J).
     valores: array com 1 ou 2 números (dois quando a ficha usa dois critérios).
     Devolve {faixa, situacao, detalhe}. Com dois critérios vale o mais severo. */
  function porteEspecifico(atividade, valores) {
    var faixas = atividade.faixas || [];
    var fechado = atividade.intervalo === "fechado_a_esquerda";
    var dupla = faixas.length && faixas[0].faixa_dupla;
    if (dupla) {
      var res = [0, 1].map(function (k) {
        if (valores[k] == null || isNaN(valores[k])) return null;
        return localizar(faixas.map(function (f) { return f.faixa_dupla[k]; }), valores[k], fechado);
      });
      if (!res[0] || !res[1]) return { faixa: null, situacao: "incompleto" };
      var fora = res.filter(function (r) { return r.situacao !== "ok"; });
      if (fora.length) return { faixa: null, situacao: fora[0].situacao, detalhe: res };
      return { faixa: faixas[Math.max(res[0].indice, res[1].indice)], situacao: "ok", detalhe: res };
    }
    var v = valores[0];
    if (v == null || isNaN(v)) return { faixa: null, situacao: "incompleto" };
    var r = localizar(faixas.map(function (f) { return [f.min, f.max]; }), v, fechado);
    return { faixa: r.indice >= 0 ? faixas[r.indice] : null, situacao: r.situacao };
  }

  /* Porte de um indicador do Anexo A. Usa só o limite superior de cada
     porte, o que fecha os vãos da tabela (ex.: faturamento entre 7.500 e
     7.501 UFRPB cai em Pequeno, e não em Extraordinário). */
  function tierAnexoA(valor, chave, tabelaBase) {
    for (var i = 0; i < TIERS.length; i++) {
      var max = tabelaBase[TIERS[i]][chave + "_max"];
      if (max == null || valor <= max) return TIERS[i];
    }
    return TIERS[TIERS.length - 1];
  }

  /* Porte pelos Critérios Base (NE 10): o porte que se repete em pelo menos
     dois indicadores; sem repetição, o do meio. */
  function porteGenerico(area, fatUFRPB, func, tabelaBase) {
    var ts = [tierAnexoA(area, "area", tabelaBase), tierAnexoA(fatUFRPB, "fat", tabelaBase), tierAnexoA(func, "func", tabelaBase)];
    var rs = ts.map(function (t) { return TIERS.indexOf(t); });
    var cont = {};
    rs.forEach(function (r) { cont[r] = (cont[r] || 0) + 1; });
    var maioria = null;
    Object.keys(cont).forEach(function (r) { if (cont[r] >= 2) maioria = parseInt(r, 10); });
    var final = maioria != null ? maioria : rs.slice().sort(function (a, b) { return a - b; })[1];
    return { tier: TIERS[final], area: ts[0], fat: ts[1], func: ts[2], teveMaioria: maioria != null };
  }

  /* ---------- documento e valor-base ---------- */

  function opcoesDocumento(linhaB, faixa, atividade, docLabels) {
    if (atividade && atividade.tipo_criterio === "fixo") return [atividade.doc_hint || "AA_LTE"];
    var tem;
    if (faixa && faixa.formula) tem = function (k) { return faixa.formula[k] != null; };
    else if (linhaB) tem = function (k) { return linhaB[k] != null; };
    else return [];
    var lista = [];
    Object.keys(docLabels).forEach(function (k) {
      if (k === "LP_LI") { if (tem("LP") && tem("LI")) lista.push(k); }
      else if (k === "LP_LI_LO" || k === "LOC") { if (tem("LP") && tem("LI") && tem("LO")) lista.push(k); }
      else if (tem(k)) lista.push(k);
    });
    return lista;
  }

  /* Valor-base em UFRPB. Para fórmula de mineração, o coeficiente já está
     em UFRPB por hectare: LP = 0,15 × UFRPB × ha equivale a 0,15 × ha UFRPB. */
  function valorBase(doc, linhaB, faixa, valorCriterio, params, atividade) {
    var fator = params.fator_unificacao_lo;
    if (atividade && atividade.tipo_criterio === "fixo") return atividade.valor_fixo;
    var pega;
    if (faixa && faixa.formula) {
      if (valorCriterio == null || isNaN(valorCriterio)) return null;
      pega = function (k) { return faixa.formula[k] != null ? faixa.formula[k] * valorCriterio : null; };
    } else {
      if (!linhaB) return null;
      pega = function (k) { return linhaB[k]; };
    }
    if (doc === "LP_LI") return soma([pega("LP"), pega("LI")]);
    if (doc === "LP_LI_LO" || doc === "LOC") {
      var s = soma([pega("LP"), pega("LI"), pega("LO")]);
      return s == null ? null : s * fator;
    }
    var v = pega(doc);
    return v == null ? null : v;
  }

  function soma(lista) {
    if (lista.some(function (x) { return x == null; })) return null;
    return lista.reduce(function (a, b) { return a + b; }, 0);
  }

  /* Total do licenciamento: valor-base, deslocamento, descontos e publicação.
     Devolve {linhas: [[rótulo, valor]], total}. */
  function calcularTotal(o, params) {
    var linhas = [];
    var base = o.base;
    linhas.push([o.rotuloBase || "Valor-base", base]);
    var sub = base;
    if (o.excedenteUFRPB) {
      linhas.push([o.rotuloExcedente || "Acréscimo por unidade excedente", o.excedenteUFRPB]);
      sub += o.excedenteUFRPB;
    }
    if (o.pctDesloc > 0) {
      var d = sub * o.pctDesloc;
      linhas.push(["Acréscimo por deslocamento (" + Math.round(o.pctDesloc * 100) + "%)", d]);
      sub += d;
    }
    if (o.habitacao) {
      var h = sub * params.desconto_habitacao_social;
      linhas.push(["Desconto por habitação de interesse social (50%)", -h]);
      sub -= h;
    }
    if (o.prorrogacao) {
      var p = sub * params.desconto_prorrogacao_li;
      linhas.push(["Desconto por prorrogação ou renovação de LI (50%)", -p]);
      sub -= p;
    }
    var pub = (o.qtdPublicacao || 0) * params.publicacao_ufrpb;
    if (pub > 0) linhas.push(["Publicação (" + o.qtdPublicacao + " × " + String(params.publicacao_ufrpb).replace(".", ",") + " UFRPB)", pub]);
    return { linhas: linhas, total: sub + pub };
  }

  /* ---------- EIA/RIMA (Anexo L, item 7) ----------
     A norma escreve V = [(D × FCQ × P1 × NV) + (NT × THT × FCHT) × P2].
     Pela ordem das operações, P2 multiplica só a parte técnica. */
  function eiaRima(D, NV, NT, THT, p) {
    var tht = Math.max(THT || 0, p.THT_min);
    var deslocamento = (D || 0) * p.FCQ * p.P1 * (NV || 0);
    var tecnica = (NT || 0) * tht * p.FCHT * p.P2;
    return { deslocamento: deslocamento, tecnica: tecnica, total: deslocamento + tecnica, THT: tht };
  }

  /* ---------- outras taxas ---------- */

  /* Regularização rural (Anexo L, item 8). Acima de 600 ha soma o
     incremento a cada 100 ha completos (a norma não diz como arredondar). */
  function rural(tipo, area, familiar, p) {
    var cfg = p[tipo];
    if (area == null || isNaN(area) || area < 0) return null;
    if (familiar && cfg.isencao_familiar && area < p.limite_familiar_ha) return { valor: 0, isento: true };
    if (cfg.fixo != null) return { valor: cfg.fixo, isento: false };
    for (var i = 0; i < cfg.faixas.length; i++) {
      if (area <= cfg.faixas[i][0]) return { valor: cfg.faixas[i][1], isento: false };
    }
    var ultimo = cfg.faixas[cfg.faixas.length - 1];
    var extra = Math.floor((area - ultimo[0]) / 100) * cfg.incremento_100ha;
    return { valor: ultimo[1] + extra, isento: false, acima600: true };
  }

  /* Serviços de controle e monitoramento (Anexo L, item 9). */
  function monitoramento(svc, o, kmUFRPB) {
    var valor = 0;
    if (svc.formula === "passivo") valor = Math.min(o.NT || 0, 2) * (o.THT || 0) * 1.5;
    else if (svc.base === "LICENCA") valor = (o.ref || 0) * svc.pct;
    else valor = (o.baseValor || 0) * svc.pct;
    if (svc.desloc) valor += (o.km || 0) * kmUFRPB;
    return valor;
  }

  return {
    TIERS: TIERS, TIER_LABEL: TIER_LABEL, UNIFICADOS: UNIFICADOS,
    normaliza: normaliza, escapeHtml: escapeHtml, parseNumeroBR: parseNumeroBR, arred: arred,
    ufrpbDoMes: ufrpbDoMes, buscar: buscar, codigosDe: codigosDe,
    unidadesSeparadas: unidadesSeparadas, porteEspecifico: porteEspecifico,
    tierAnexoA: tierAnexoA, porteGenerico: porteGenerico,
    opcoesDocumento: opcoesDocumento, valorBase: valorBase, calcularTotal: calcularTotal,
    eiaRima: eiaRima, rural: rural, monitoramento: monitoramento,
  };
});
