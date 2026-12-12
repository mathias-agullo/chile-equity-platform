# Plataforma de análisis y valorización de empresas chilenas

Aplicación web local para analizar 10 empresas: Cencosud, Falabella, CMPC, Banco de Chile, SQM, Copec, LATAM, Enel Chile, CCU y Coca-Cola Andina.

Reúne estados financieros, precios e indicadores macroeconómicos, calcula ratios y entrega un **valor razonable estimado** por acción (flujo de caja descontado; retorno en exceso para el banco). Los cálculos son determinísticos, sin IA, y cada dato indica su fuente. Un dato que falta se muestra como no disponible, nunca como cero.

> **No es una recomendación de inversión.** El valor razonable estimado depende de los supuestos y de la metodología, y puede cambiar de forma significativa. Varios supuestos por defecto (beta, prima de riesgo de mercado) son genéricos.

> [!WARNING]
> **Una instalación nueva usa datos de Yahoo Finance sin corregir.** Sus cifras y valores razonables estimados pueden diferir de los contrastados y corregidos con la CMF, documentados en `docs/`. Esas correcciones no vienen incluidas ni se aplican solas.

## Cómo leer las valorizaciones

- **Fecha de valorización: 31-12-2025.** Es el cierre de los estados financieros. El valor se refiere a esa fecha.
- **Las cotizaciones disponibles son posteriores** (diciembre de 2026). Por esa razón el potencial de valorización está oculto: no se compara un valor de 2025 con un precio de 2026. El valor no se actualiza por el WACC para simular una fecha actual.
- **Tasas libres de riesgo:** referencias soberanas nominales de largo plazo (10 años), registradas con fuente y fecha: CLP 6,07% (Banco Central de Chile, 07-12-2026) y USD 5,01% (U.S. Treasury, 07-12-2026). No son tasas libres de riesgo en sentido absoluto.
- **Betas:** la beta estimada por regresión rara vez supera el criterio mínimo de calidad. Por eso las valorizaciones usan **1,0 como supuesto**, marcado como tal en la pantalla.
- **ERP del 6% y crecimiento terminal del 2%:** son supuestos del analista, configurables en `backend/app/domain/supuestos.py`. No son datos observados.
- **Costo de deuda:** es una **aproximación** (gastos financieros / deuda de cierre). La línea de costos financieros puede incluir partidas distintas de intereses.
- **Arriendos:** la deuda por arriendos se excluye del puente de deuda porque el flujo ya descuenta sus pagos.
- **Bancos:** Banco de Chile se valoriza con un **modelo separado** de retorno en exceso, no con el flujo de caja descontado.
- **Tipo de cambio:** las cifras en USD convierten el precio de CLP con el último dólar disponible, identificado en la pantalla.
- **Sin valor cuando no corresponde:** si el patrimonio estimado es negativo, o si el flujo no es positivo, la plataforma no informa valor por acción.

Es una herramienta de análisis con supuestos declarados. **No es una herramienta institucional de inversión** ni una recomendación.

## Requisitos

- Python 3.12
- Node.js 24 (probado con esa versión)

## Instalación

El repositorio **no incluye datos**: se descargan al instalar.

```bash
cd backend
pip install -r requirements.txt
python -m app.ingest.cli ingest --tickers all   # estados financieros y precios (Yahoo Finance)
python -m app.ingest.cli macro                  # indicadores macro (mindicador.cl)
```

## Ejecutar

En dos terminales:

```bash
cd backend
python -m uvicorn app.main:app --port 8000
```

```bash
cd frontend
npm install
npm run dev
```

Abrir <http://localhost:5173>.

## Contrastar con la CMF (opcional)

Descarga los estados anuales desde cmfchile.cl y los compara con la base. Solo escribe si se pide con `--importar`. No sirve para bancos.

```bash
cd backend
python -m app.ingest.cmf                                      # descarga y compara
python -m app.ingest.cmf CENCOSUD.SN --importar interest_expense
```

## Pruebas

```bash
cd backend
python -m pytest
```

## Estructura

| Carpeta | Contenido |
|---|---|
| `backend/app` | API (FastAPI), ingesta, analítica, valorización e informes; SQLite |
| `frontend/src` | Interfaz (React + TypeScript + Vite) |
| `docs` | Fuentes, verificación contra la CMF e importaciones aplicadas |

## Fuentes y derechos

Los datos pertenecen a sus fuentes (CMF, Yahoo Finance, mindicador.cl) y quedan sujetos a sus condiciones de uso. Ver `docs/FUENTES.md`.
