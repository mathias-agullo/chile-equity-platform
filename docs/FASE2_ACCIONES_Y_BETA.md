# Series de acciones y Fase 2 (beta y benchmark), 11-12-2026

## Series de acciones

El patrimonio del puente EV → Equity es el de la controladora y pertenece a **todas** las series. El error era dividirlo solo por la serie transada (la que informa Yahoo).

    acciones equivalentes = Σ (acciones de la serie × peso económico) / peso de la serie transada
    valor por acción      = patrimonio / acciones equivalentes

| Empresa | Serie A | Serie B | Peso B/A | Equivalentes (serie B) | Fuente |
|---|---|---|---|---|---|
| Andina | 473.289.301 | 473.281.303 | 1,1 | 903.544.304 | [20-F 2024](https://www.sec.gov/Archives/edgar/data/925261/000141057825000473/akoa-20241231x20f.htm) |
| SQM | 142.818.904 | 142.818.904 | 1,0 | 285.637.808 | [20-F 2025](https://www.sec.gov/Archives/edgar/data/909037/000090903726000023/sqm-20251231.htm) |

Andina: la serie B recibe un dividendo 10% mayor; la A elige 12 de 14 directores. SQM: mismos derechos económicos y de liquidación. En ambas, ANDINA-B y SQM-B son las series cuyo precio usa la plataforma, así que valor y precio corresponden a la misma serie.

### Validación de los pesos

**Andina, 1 y 1,1** (20-F 2024, sección de derechos de voto):
- La preferencia de la serie B consiste *solo* en recibir 10% más en todo dividendo por acción (provisorio, definitivo, mínimo, adicional o eventual).
- La preferencia de la serie A consiste *solo* en elegir 12 de 14 directores; la B elige 2.
- Ambas preferencias vencen el 31-12-2130; después son acciones comunes.
- El derecho de suscripción preferente es igual para ambas.

| Derecho | ¿Se incorpora? |
|---|---|
| Dividendo +10% de la B | Sí: peso 1,1. El DCF valora flujos de empresa en marcha, que llegan como dividendos. |
| Liquidación | El informe no da preferencia en liquidación; se **infiere** reparto igual por acción (la preferencia B es solo de dividendos). En una liquidación el peso sería 1 y 1. |
| Control (serie A) | No. Una venta de control con oferta pública podría dar prima a la A. Sin cuantificar. |
| Vencimiento en 2130 | No: su efecto en valor presente es despreciable. |

Sensibilidad: con peso 1 y 1, la B valdría CLP 1.923 (−59,4%) en vez de CLP 2.015 (−57,5%). La A vale CLP 1.831 con peso 1,1.

El mercado paga la B 20% sobre la A (4.735 contra 3.938), más que el 10% de dividendo; la B transa unas 25 veces más. Es un contraste, no un insumo del modelo.

**SQM, 1 y 1** (20-F 2025): mismos derechos económicos y reparto igual en liquidación. La A elige 7 directores y la B 1; la B no puede exceder el 50% del capital, 5% de ella puede citar juntas y su director puede pedir sesiones; estas condiciones rigen hasta 2043. Hay un límite de voto por accionista. Ninguno cambia los flujos.

**Derecho relevante fuera de las series A y B:** en Nova Andino Litio SpA (filial de SQM), Codelco tiene más del 50% y un dividendo preferente ligado a 33.500 t de carbonato de litio equivalente. Reduce el flujo atribuible a los accionistas de SQM y la plataforma **no lo modela**. Hoy no afecta ninguna cifra porque SQM no tiene valorización; debe resolverse antes de que la tenga.

## Capitalización bursátil por serie

    capitalización = acciones A × precio A + acciones B × precio B

Precios de Yahoo (`ANDINA-A.SN`, `SQM-A.SN`). Si falta alguno, se usa el de la serie transada y la pantalla muestra "LIMITACIÓN".

| | Antes (todo al precio B) | Después |
|---|---|---|
| Andina, capitalización | CLP 4,48 bill. | CLP 4,10 bill. |
| P/E | 16,68 | 15,28 |
| P/B | 3,87 | 3,55 |
| EV/EBITDA | 12,09 | 11,25 |
| EV/EBIT | 12,24 | 11,39 |
| Rendimiento por dividendo | 4,37% | 4,77% |
| Peso del patrimonio | 78,5% | 77,0% |
| WACC | 9,06% | 8,96% |
| Valor por acción B | CLP 1.970 | CLP 2.015 |
| Potencial | −58,4% | −57,5% |
| SQM, P/E | 23,22 | 22,69 |
| SQM, EV/EBITDA | 15,76 | 15,49 |

Las otras ocho empresas no cambian. El rendimiento por dividendo es el de la empresa completa, no el de una serie. La serie A de SQM transa muy poco (unas 700 acciones diarias), así que su precio es menos fiable.

Los datos históricos no se modificaron: las series viven en `domain/catalog.py` con su fuente y fecha.

## Beta y benchmark

- El benchmark equiponderado excluye la empresa analizada.
- IPSA: Yahoo no lo entrega. Si existe `data/ipsa.csv` (columnas `date,close,source`, cierres diarios), reemplaza al índice propio. Un archivo con datos no diarios, repetidos o no positivos se rechaza con error.
- Los retornos se calculan sobre fechas comunes a la acción y al benchmark.
- Frecuencia diaria, ventana de 5 años, mínimo 60 observaciones.
- El umbral R² ≥ 0,20 usa el valor sin redondear.
- Una beta 1,0 se rotula "SUPUESTO, no estimación".
- `/valuation/defaults` entrega el precio en la moneda de reporte.

## Resultados antes y después

| Empresa | Beta estimada antes | Beta estimada después |
|---|---|---|
| Cencosud | 0,43 | 0,31 |
| Falabella | 0,47 | 0,34 |
| CMPC | 0,44 | 0,29 |
| Banco de Chile | 0,33 | 0,24 |
| SQM | 0,80 | 0,49 |
| Copec | 0,42 | 0,30 |
| LATAM | 6,04 | 0,53 |
| Enel Chile | 0,43 | 0,29 |
| CCU | 0,34 | 0,23 |
| Andina | 0,29 | 0,18 |

Ninguna beta estimada supera el R² mínimo: todas las valorizaciones usan 1,0, igual que antes.

| Valorización | Antes | Después |
|---|---|---|
| Andina, valor por acción B | CLP 3.762 | CLP 2.015 |
| Andina, rango | 3.047 – 4.713 | 1.630 – 2.529 |
| Andina, potencial | −20,6% | −57,5% |
| Las otras nueve | | sin cambios |

SQM sigue sin valorización (flujo promedio negativo); la corrección se aplicará cuando la tenga.

## Pruebas
106 pasan (90 anteriores y 16 nuevas en `tests/test_shares_beta.py`). TypeScript sin errores. Comparación antes/después sobre una copia de la base con las cotizaciones guardadas.

## Limitaciones pendientes

**Andina: posible premio de control de la serie A.** La serie A elige 12 de 14 directores. En una venta de control, sus acciones podrían recibir un precio mayor que el de la serie B. La plataforma **no lo incorpora ni lo cuantifica**: reparte el patrimonio solo según el dividendo (A = 1, B = 1,1). Si existiera ese premio, el valor por acción de la serie B estaría sobrestimado.

**SQM: dividendo preferente en Nova Andino Litio.** Codelco tiene más del 50% de Nova Andino Litio SpA, filial de SQM, y un dividendo preferente ligado a 33.500 t de carbonato de litio equivalente. Parte del flujo no es atribuible a los accionistas de SQM y la plataforma **no lo modela**. SQM hoy no tiene valorización; debe resolverse antes de entregar una.

**Otras**
- Los precios por serie son la última cotización de Yahoo; no se alinean al mismo instante.
- Las cantidades por serie se actualizan a mano. Andina es al 31-12-2024.
- El índice propio tiene solo 9 empresas tras la exclusión y no replica el IPSA.
- 60 observaciones es un mínimo bajo; no se cambió.
- No hay IPSA cargado: ese camino solo está probado con datos sintéticos.
- Las valorizaciones guardadas antes de este cambio conservan las cifras antiguas.
