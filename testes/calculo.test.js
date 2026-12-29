// Testes das regras de cálculo. Rodar na pasta do projeto: node --test testes/
const test = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const C = require("../src/calculo.js");

const B = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "dados", "bundle.json"), "utf8"));
const P = B.parametros;
const ativ = (cod) => {
  const a = B.catalogo.find((x) => x.codigo === cod);
  assert.ok(a, "atividade " + cod + " não encontrada");
  return a;
};
const perto = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, a + " ≠ " + b);

test("caso de referência 56.17.477: 800 m² dá letra H; LI renovada 22 e LO 33 UFRPB", () => {
  const a = ativ("56.17.477");
  const r = C.porteEspecifico(a, [800]);
  assert.equal(r.situacao, "ok");
  assert.equal(r.faixa.letra, "H");
  const linha = B.anexoB.H;
  const li = C.calcularTotal({ base: C.valorBase("LI", linha, r.faixa, 800, P, a), pctDesloc: 0, prorrogacao: true, qtdPublicacao: 2 }, P);
  perto(li.total, 22);
  const lo = C.calcularTotal({ base: C.valorBase("LO", linha, r.faixa, 800, P, a), pctDesloc: 0, qtdPublicacao: 2 }, P);
  perto(lo.total, 33);
});

test("unificação LP+LI soma e LP+LI+LO ou LOC aplicam 10%", () => {
  const h = B.anexoB.H;
  perto(C.valorBase("LP_LI", h, null, null, P), 21 + 38);
  perto(C.valorBase("LP_LI_LO", h, null, null, P), (21 + 38 + 30) * 1.1);
  perto(C.valorBase("LOC", h, null, null, P), (21 + 38 + 30) * 1.1);
});

test("Anexo B, letra R: 125 é AA/LTE e não LAI/LAO", () => {
  assert.equal(B.anexoB.R.AA_LTE, 125);
  assert.equal(B.anexoB.R.LAI_LAO, null);
});

test("mineração com fórmula: 250 ha em Autorização e Concessão", () => {
  const a = ativ("64.24.200");
  const r = C.porteEspecifico(a, [250]);
  assert.equal(r.faixa.tier, "EXTRAORDINARIO");
  assert.deepEqual(C.opcoesDocumento(null, r.faixa, a, B.docLabels), ["LP", "LI", "LO", "LP_LI", "LP_LI_LO", "LOC"]);
  perto(C.valorBase("LP", null, r.faixa, 250, P, a), 37.5);
  perto(C.valorBase("LI", null, r.faixa, 250, P, a), 75);
  perto(C.valorBase("LO", null, r.faixa, 250, P, a), 50);
  perto(C.valorBase("LP_LI_LO", null, r.faixa, 250, P, a), 162.5 * 1.1);
});

test("mineração: limites fechados à esquerda (50 <100 inclui o 50)", () => {
  const a = ativ("64.24.200");
  assert.equal(C.porteEspecifico(a, [50]).faixa.tier, "PEQUENO");
  assert.equal(C.porteEspecifico(a, [49.99]).faixa.tier, "MICRO");
  assert.equal(C.porteEspecifico(a, [200]).faixa.tier, "EXTRAORDINARIO");
});

test("Lavra Garimpeira só tem LO pela fórmula; pesquisa mineral usa LOP", () => {
  const g = ativ("64.24.400");
  const f = C.porteEspecifico(g, [60]).faixa;
  assert.deepEqual(C.opcoesDocumento(null, f, g, B.docLabels), ["LO"]);
  perto(C.valorBase("LO", null, f, 60, P, g), 60);
  const pq = ativ("64.8.499");
  const f2 = C.porteEspecifico(pq, [10]).faixa;
  perto(C.valorBase("LOP", null, f2, 10, P, pq), 70);
});

test("atividade faltante 64.64.333 foi incluída", () => {
  assert.equal(ativ("64.64.333").faixas.length, 5);
});

test("EIA/RIMA: P2 multiplica só a parte técnica", () => {
  const r = C.eiaRima(100, 1, 2, 100, P.eia);
  perto(r.deslocamento, 100 * 0.0155 * 2 * 1);
  perto(r.tecnica, 2 * 100 * 1.5 * 1.5);
  perto(r.total, 3.1 + 450);
  assert.equal(C.eiaRima(0, 0, 1, 40, P.eia).THT, 100);
});

test("genérico: vão de faturamento entre 7.500 e 7.501 UFRPB não vira Extraordinário", () => {
  const t = B.anexoA.I;
  assert.equal(C.tierAnexoA(7500.5, "fat", t), "PEQUENO");
  assert.equal(C.tierAnexoA(7500, "fat", t), "MICRO");
  assert.equal(C.tierAnexoA(1e9, "fat", t), "EXTRAORDINARIO");
});

test("genérico: porte recorrente, ou o do meio (NE 10)", () => {
  const t = B.anexoA.I;
  assert.equal(C.porteGenerico(100, 100, 100, t).tier, "MICRO"); // micro, micro, médio: vale o que se repete
  const r = C.porteGenerico(200, 40000, 200, t); // micro, pequeno, grande: vale o do meio
  assert.equal(r.teveMaioria, false);
  assert.equal(r.tier, "PEQUENO");
});

test("fora de faixa: abaixo do mínimo e acima da última faixa fechada", () => {
  const av = ativ("16.15.599");
  assert.equal(C.porteEspecifico(av, [100000]).situacao, "abaixo");
  assert.ok(av.dispensa_abaixo);
  const col = ativ("32.15.286");
  assert.equal(C.porteEspecifico(col, [25]).situacao, "acima");
});

test("faixas corrigidas sem buraco: 48.11.715 e SISPASS", () => {
  assert.equal(C.porteEspecifico(ativ("48.11.715"), [12]).faixa.tier, "GRANDE");
  assert.equal(C.porteEspecifico(ativ("80.49.100"), [50.5]).faixa.tier, "EXTRAORDINARIO");
});

test("vão da norma no 56.90.800 (entre 10 e 50 ha) fica como lacuna", () => {
  const a = ativ("56.90.800");
  assert.equal(C.porteEspecifico(a, [20]).situacao, "lacuna");
  assert.equal(C.porteEspecifico(a, [10]).faixa.tier, "MEDIO");
  assert.equal(C.porteEspecifico(a, [60]).faixa.tier, "GRANDE");
});

test("genéricas do subgrupo 72.63 têm os cinco portes", () => {
  ["72.63.149", "72.63.223", "72.63.197", "72.63.445", "72.63.519", "72.63.741", "72.63.963", "72.63.815"].forEach((c) => {
    const a = ativ(c);
    assert.ok(a.tipo_criterio.startsWith("generico"), c);
    assert.equal(a.faixas.length, 5, c);
  });
});

test("atividades de valor fixo ou isentas", () => {
  const s = ativ("80.49.050");
  assert.equal(C.valorBase("AA_LTE", null, null, null, P, s), 2);
  assert.equal(C.valorBase("AA_LTE", null, null, null, P, ativ("88.66.835")), 0);
});

test("número escrito em pt-BR", () => {
  assert.equal(C.parseNumeroBR("1.234,56"), 1234.56);
  assert.equal(C.parseNumeroBR("74,08"), 74.08);
  assert.equal(C.parseNumeroBR("74.08"), 74.08);
  assert.equal(C.parseNumeroBR("2.000"), 2000);
  assert.ok(isNaN(C.parseNumeroBR("")));
  assert.ok(isNaN(C.parseNumeroBR("abc")));
});

test("busca por código sem ponto e por palavras fora de ordem", () => {
  assert.equal(C.buscar(B.catalogo, "5617477").itens[0].codigo, "56.17.477");
  assert.equal(C.buscar(B.catalogo, "48.33.077").itens[0].codigo, "48.33.77");
  const r = C.buscar(B.catalogo, "industrial avicultura");
  assert.equal(r.itens[0].codigo, "16.15.599");
});

test("UFRPB do mês e do último mês conhecido", () => {
  const u = C.ufrpbDoMes(B.ufrpb, new Date(2026, 7, 15));
  assert.equal(u.valor, 74.08);
  assert.equal(u.exato, true);
  const ultimo = Object.keys(B.ufrpb.valores).sort().pop();
  const futuro = C.ufrpbDoMes(B.ufrpb, new Date(parseInt(ultimo, 10) + 1, 11, 1));
  assert.equal(futuro.mes, ultimo);
  assert.equal(futuro.exato, false);
});

test("regularização rural", () => {
  const p = P.rural;
  assert.equal(C.rural("relocacao", 40, true, p).isento, true);
  assert.equal(C.rural("prada", 40, true, p).valor, 6);
  assert.equal(C.rural("relocacao", 150, false, p).valor, 20);
  assert.equal(C.rural("relocacao", 800, false, p).valor, 40);
  assert.equal(C.rural("cra", 800, false, p).valor, 28);
  assert.equal(C.rural("cancelamento", 300, false, p).valor, 1);
});

test("dados: sem códigos provisórios, sem travessão e sem duplicados", () => {
  const cods = B.catalogo.map((a) => a.codigo);
  assert.equal(cods.filter((c) => /^idx/.test(c)).length, 0);
  assert.equal(new Set(cods).size, cods.length);
  const TRAVESSAO = String.fromCharCode(0x2014);
  assert.ok(!JSON.stringify(B.docLabels).includes(TRAVESSAO));
  B.catalogo.forEach((a) => (a.faixas || []).forEach((f) => {
    if (f.letra) assert.ok(B.anexoB[f.letra], a.codigo + " letra " + f.letra);
  }));
});

test("UFRPB de janeiro/2027 entra sozinha na virada do ano", () => {
  assert.equal(C.ufrpbDoMes(B.ufrpb, new Date(2026, 11, 31)).valor, 74.61);
  const jan = C.ufrpbDoMes(B.ufrpb, new Date(2027, 0, 1));
  assert.equal(jan.valor, 74.88);
  assert.ok(jan.exato && jan.verificado);
});

test("as atividades de telecomunicações, e só elas, levam o aviso da ADI 7621", () => {
  const com = B.catalogo.filter((a) => a.aviso_juridico);
  assert.deepEqual(com.map((a) => a.codigo).sort(), ["24.33.666", "24.66.333", "24.66.666"]);
  com.forEach((a) => assert.match(a.aviso_juridico, /ADI 7621/));
});
