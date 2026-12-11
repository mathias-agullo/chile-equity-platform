# Fuentes de datos

Estado según el código y la base local al 11-12-2026. Las restricciones de acceso de la CMF y el
BCCh provienen de lo registrado al construir los conectores; no se re-verificaron en esta revisión.

| Fuente | Qué entrega hoy | Condición de acceso | Estado |
|---|---|---|---|
| Yahoo Finance (`yfinance`) | EEFF (4–5 años anuales, 6–7 trimestres) y precios | No oficial, sin garantía; revisar términos antes de uso comercial | Única fuente de EEFF cargada |
| mindicador.cl | TPM, UF, dólar, IPC, IMACEC y otras | Agregador no oficial | Activa. IPC llega solo hasta 12-2025 |
| Banco Central (BDE, `bcchapi`) | Series oficiales | Usuario y clave gratuitos | Conector listo, sin credenciales |
| CMF API | Indicadores económicos | API key registrada | Conector listo, sin clave |
| CMF portal (XBRL/PDF) | EEFF oficiales | Sin descarga masiva; bloquea automatización | Solo importación manual (`providers/manual.py`) |
| Bolsa de Santiago | — | No investigado con acceso real | Sin conector |

No hay IPSA oficial: la beta usa un índice propio equiponderado, y así se rotula.

## Descarga desde la CMF

`python -m app.ingest.cmf` (desde `backend`) descarga los estados anuales de las 9 empresas no bancarias, los compara con la base y guarda un CSV en `docs/importaciones/`. Solo cambia la base con `--importar <partidas>`, y antes la respalda en `data/`. Lee la página pública (no hay API para estas empresas): si la CMF cambia el diseño, hay que ajustar `app/ingest/cmf.py`.
