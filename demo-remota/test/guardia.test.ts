import assert from "node:assert/strict";
import { test } from "node:test";
import { clienteId, envolver, fechas, limite, patron, sinAcentos, validarConsulta } from "../src/guardia.ts";

test("acepta consultas de lectura", () => {
  assert.equal(validarConsulta("select * from stg_clientes;"), "select * from stg_clientes");
  assert.ok(validarConsulta("with x as (select 1 as a) select a from x"));
  assert.ok(validarConsulta("select razon_social from stg_clientes where razon_social like '%delete%'"));
});

test("rechaza todo lo que no sea una sola consulta de lectura", () => {
  const malas = [
    "delete from stg_clientes",
    "update stg_clientes set activo = 0",
    "select 1; drop table stg_clientes",
    "with x as (select 1) delete from stg_clientes",
    "with x as (select 1) insert into stg_clientes select * from x",
    "select * from stg_clientes /* comentario */",
    "select * from stg_clientes -- comentario",
    "select * from sqlite_master",
    "select * from _cf_KV",
    "select load_extension('x')",
    "pragma table_list",
    "attach database 'x' as y",
    "select",
    "x".repeat(9000),
  ];
  for (const consulta of malas) {
    assert.throws(() => validarConsulta(consulta), Error, consulta.slice(0, 60));
  }
});

test("envuelve la consulta como subconsulta con límite", () => {
  assert.equal(envolver("select 1", 11), "select * from (\nselect 1\n) limit 11");
});

test("valida los parámetros de las herramientas", () => {
  assert.equal(limite(undefined, 10), 10);
  assert.throws(() => limite(0, 10));
  assert.throws(() => limite(1000, 10, 500));
  assert.doesNotThrow(() => fechas("2026-01-01", "2026-12-31"));
  assert.throws(() => fechas("2026-12-31", "2026-01-01"));
  assert.throws(() => fechas("2020-01-01", "2026-01-01"));
  assert.throws(() => fechas("01/01/2026", "2026-12-31"));
  assert.equal(clienteId("c00011"), "C00011");
  assert.throws(() => clienteId("C11"));
});

test("busca sin acentos y escapa los comodines", () => {
  assert.equal(patron("Río_Seco%"), "%rio\\_seco\\%%");
  assert.match(sinAcentos("razon_social"), /^replace\(.*lower\(razon_social\)/);
});
