# Fase 3: WACC, CAPM y consistencia monetaria

Sin commit ni push. Pendiente de revisión.

## Decisiones

- **TPM fuera del cálculo.** `default_wacc_inputs` ya no recibe `tpm_percent`. La tasa libre de riesgo sale de `app/domain/supuestos.py`, por moneda de los flujos.
- **Sin valores silenciosos.** Si falta la tasa libre de riesgo de la moneda, la valorización se bloquea y la pantalla indica el dato que falta. No hay respaldo.
- **Supuestos manuales con procedencia.** `Assumption` admite `kind="manual_assumption"`, `currency`, `nominal` y `term`. La interfaz los rotula "supuesto manual".
- **Validaciones** en `app/valuation/checks.py`: moneda incompatible, tasa real, falta de fecha, falta de fuente, supuesto sin justificación.
- **ERP 6% y crecimiento perpetuo 2%** son supuestos explícitos y configurables, registrados en `supuestos.py`. Crecimiento en USD también 2%, marcado como pendiente de revisión.
- **Kd.** Cuando sale de «Costos financieros», se marca como aproximación. No se separan diferencias de cambio.
- **Bancos.** Sigue en su modelo propio (retorno en exceso). Si falta la tasa CLP, se bloquea igual.

## Tasas soberanas registradas (dato de mercado observado, 07-12-2026)

| Moneda | Valor nominal 10 años | Fuente |
|---|---|---|
| CLP | 6,07% | BCCh, serie F022.BCLP.TIS.AN10.NO.Z.D |
| USD | 5,01% | U.S. Treasury, Daily Par Yield Curve |

Son referencias soberanas nominales de largo plazo, no tasas libres de riesgo absolutas. No se agregó prima de riesgo país: el ERP de 6% es un supuesto manual que no la desglosa, y agregarla duplicaría riesgo sin verificarlo. Las tasas no se convierten a reales.

Fecha de valorización: no se cambió. Las cifras anuales cierran el 31-12-2025 y los precios son de 10-12-2026. El motor agrega una advertencia cuando la diferencia supera 60 días.

## Archivos

- Nuevos: `app/domain/supuestos.py`, `app/valuation/checks.py`, `tests/test_fase3.py`.
- Modificados: `domain/models.py`, `valuation/wacc.py`, `valuation/service.py`, `valuation/bank.py`, `tests/conftest.py`, `tests/test_wacc.py`, `tests/test_shares_beta.py`, `frontend/src/api.ts`, `frontend/src/components/ui.tsx`.

## Fórmulas

    Ke  = Rf + β × ERP                       (Rf en la moneda de los flujos)
    Kd  = gasto financiero / deuda de cierre (aproximación); piso = Rf
    WACC = E/(D+E) × Ke + D/(D+E) × Kd × (1 − T)
    g   = supuesto explícito por moneda (2%)

## Comparación con Fase 2 (misma copia de datos)

Antes: Fase 2 final, con TPM como tasa libre de riesgo. Ahora: cierre de Fase 3, con tasa soberana CLP 6,07% / USD 5,01%. Precios guardados; las series A ya no se consultan en vivo.

| Empresa | WACC antes | WACC ahora | Valor por acción antes | Valor por acción ahora | Potencial |
|---|---|---|---|---|---|
| Cencosud | 7,42% | 8,18% | 1.609 CLP | 1.218 CLP | oculto: fechas no comparables |
| Falabella | 9,98% | 11,28% | 3.915 CLP | 3.226 CLP | oculto: fechas no comparables |
| CMPC | 6,40% | 6,56% | sin valor | sin valor | patrimonio negativo |
| SQM | — | — | — | — | sin valor: ver sección de causas |
| Copec | — | — | — | — | sin valor: ver sección de causas |
| LATAM | 10,05% | 10,44% | 0,0293 USD | 0,0277 USD | oculto: fechas no comparables |
| Enel Chile | 8,47% | 8,82% | 0,0342 USD | 0,0306 USD | oculto: fechas no comparables |
| CCU | 8,09% | 9,02% | 4.265 CLP | 3.399 CLP | oculto: fechas no comparables |
| Andina B | 8,96% | 10,29% | 2.015 CLP | 1.523 CLP | oculto: fechas no comparables |
| Banco de Chile | — | — | 145 CLP (Fase 2, no recalculado en la misma copia) | 122,0 CLP (modelo bancario) | oculto: fechas no comparables |

El potencial queda oculto donde hay valor, porque la cotización es de diciembre de 2026 y el valor se refiere al cierre del 31-12-2025. No se capitaliza el valor por el WACC.

Sin valor (causas): CMPC, patrimonio negativo (deuda neta 5.178 M USD frente a valor operacional 3.128 M USD). SQM y Copec, FCFF observado promedio de 3 años no positivo. Banco de Chile tiene valor por el modelo bancario; el DCF no aplica a bancos.

## Pruebas

- `pytest`: 128 pasan (106 de Fase 2, 15 en `test_fase3.py` y 7 en `test_fase3_cierre.py`). Conteo por archivo verificado con `pytest --collect-only`.
- Tipos del frontend: sin errores. Build de producción: compila sin errores.
- Reproducibilidad: dos ejecuciones sobre la misma copia de datos dan resultados idénticos.

## Correcciones del cierre

1. Rótulo de tasa en la página bancaria: «Referencia soberana nominal a 10 años (CLP)».
2. Precios de series A: se usan las cotizaciones guardadas. Yahoo solo se consulta cuando no hay ninguna. Antes, las consultas en vivo cambiaban el valor entre ejecuciones.
3. Tipo de cambio: cada valor en USD muestra el dólar usado, su fecha y su fuente. Es el último disponible, no el de la fecha de valorización.
4. Fechas: la valorización se mantiene al cierre de 31-12-2025 y se muestra. Si la cotización no es comparable (más de 60 días), el potencial se oculta. El valor intrínseco no se modifica.
5. Impuesto de Cencosud: 40,5% es la tasa efectiva de 2025. Los ejercicios 2022–2024 dieron 37%, 43% y 51%. No hay justificación para normalizarla, así que queda como advertencia visible.
6. Tabla de esta sección corregida con la misma base. LATAM y Enel en USD con cuatro decimales.
7. Advertencias en pantalla: la página de valorización mostraba solo los avisos de revisión. Ahora muestra también las advertencias del motor (fecha, potencial oculto, tipo de cambio, impuesto).
8. Pruebas nuevas: Ke y WACC, tasas CLP y USD, caché reproducible, trazabilidad cambiaria, potencial oculto, y advertencias y supuestos en la API.

## Limitaciones conocidas

- Tasas soberanas: no verifiqué en esta versión el nombre de la serie BCCh `F022.BCLP.TIS.AN10.NO.Z.D` ni la observación del Treasury. Quedan como datos registrados, pendientes de confirmación contra la fuente.
- Fechas: el valor se refiere a 31-12-2025. Ocultar el potencial evita la comparación, pero no la actualiza; hacerlo requiere una metodología nueva, fuera de alcance.
- Precios: el precio guardado se consulta una vez y no se actualiza automáticamente. Actualizarlo es un paso manual.
- Tipo de cambio: se usa el último dólar disponible en la base, no el de una fecha dada.
- Betas: todas las empresas valorizadas usan 1,0 como supuesto, porque ninguna supera el R² mínimo.
- ERP de 6% único para CLP y USD.
- Costo de deuda: aproximación; no se separan intereses de diferencias de cambio.
- Estructura de capital: la observada, no una objetivo.
- Crecimiento perpetuo de 2% en ambas monedas, sin ajuste por inflación.
- Cencosud: impuesto de 40,5% sin normalizar.
- SQM, Copec: flujo observado negativo en promedio de 3 años.
- Pantalla de DCF: revisada solo la bancaria en el navegador.

## Conciliación de deuda neta de Andina B (31-12-2025)

| Concepto | CLP |
|---|---|
| Deuda neta de la ficha de perfil (deuda total − caja − inversiones corrientes) | 912.357.872.000 |
| (−) Deuda por arriendos (pasivo por arriendos) | 28.215.212.000 |
| = Deuda neta usada por la valorización | 884.142.660.000 |

Origen: la valorización excluye el pasivo por arriendos del puente de deuda, porque el flujo de caja ya descuenta los pagos de arriendos (pago e interés). Incluirlo en la deuda los contaría dos veces. Ambas cifras son correctas bajo metodologías distintas; no se modificó ninguna.

## Ajustes de cierre (revisión final)

- CMPC: la nota general «Cifra orientativa» solo se agrega cuando hay un valor por acción. Antes aparecía junto a «Sin valorización».
- README: se agregó la sección «Cómo leer las valorizaciones» con fecha, precios, potencial oculto, supuestos y limitaciones.
- `docs/AUDITORIA_FASE1.md` queda excluido de la publicación mediante `.gitignore`.
