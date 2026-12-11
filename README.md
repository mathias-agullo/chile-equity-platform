# Plataforma de análisis y valorización de empresas chilenas

Aplicación web local para analizar 10 empresas: Cencosud, Falabella, CMPC, Banco de Chile, SQM, Copec, LATAM, Enel Chile, CCU y Coca-Cola Andina.

Reúne estados financieros, precios e indicadores macroeconómicos, calcula ratios y entrega un **valor razonable estimado** por acción (flujo de caja descontado; retorno en exceso para el banco). Los cálculos son determinísticos, sin IA, y cada dato indica su fuente. Un dato que falta se muestra como no disponible, nunca como cero.

> **No es una recomendación de inversión.** El valor razonable estimado depende de los supuestos y de la metodología, y puede cambiar de forma significativa. Varios supuestos por defecto (beta, prima de riesgo de mercado) son genéricos.

> [!WARNING]
> **Una instalación nueva usa datos de Yahoo Finance sin corregir.** Sus cifras y valores razonables estimados pueden diferir de los contrastados y corregidos con la CMF, documentados en `docs/`. Esas correcciones no vienen incluidas ni se aplican solas.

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
