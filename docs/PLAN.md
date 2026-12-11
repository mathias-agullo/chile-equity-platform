# Estado, arquitectura y plan

## Arquitectura (se mantiene la existente)
FastAPI + Pydantic + pandas · SQLite en desarrollo (PostgreSQL pendiente) · React + TypeScript + Recharts.
La lógica financiera vive solo en el backend.

    backend/app/
      providers/   obtención (Yahoo, mindicador, BCCh, CMF, manual)
      ingest/      normalización y carga (CLI)
      storage/     persistencia
      domain/      catálogo, partidas, modelos
      analytics/   estados, ratios, crecimiento, mercado, comparables, calidad
      valuation/   WACC, DCF, sensibilidad
      reporting/   informe, PDF, Excel
      api/         routers
    frontend/src/  pages, components, api.ts

## Ejecutar
    cd backend;  python -m uvicorn app.main:app --port 8000
    cd frontend; npm run dev
    cd backend;  python -m pytest

## Alcance del MVP
10 emisores chilenos, EEFF anuales y trimestrales, ratios, mercado, DCF con sensibilidad y escenarios
para no financieras, comparables, macro e informe PDF/Excel. Fuera del MVP: IA, DDM para bancos, PostgreSQL.

## Estado por fase
| Fase | Hecho | Pendiente |
|---|---|---|
| 1 Estructura, catálogo, fuentes, EEFF | Catálogo, ingesta, estados | RUT sin verificar; fuente oficial de EEFF; 5–10 años de historia |
| 2 Indicadores y gráficos | 19 ratios con fórmula y motivo de ausencia | CAGR no se muestra en la interfaz; el perfil muestra EBITDA "—" donde indicadores sí calcula margen EBITDA |
| 3 Valorización | WACC, DCF, sensibilidad, escenarios, múltiplos | Ver brechas |
| 4 Comparables, macro, informes | Operativos | Selección/exclusión de comparables en la interfaz; gráficos normalizados; PIB |
| 5 IA y mejoras | — | Todo |

## Brechas de valorización (lo más importante)
- Sin DCF: Banco de Chile (requiere DDM o Excess Return), Cencosud (sin D&A), LATAM (ingresos del
  último período no disponibles o no positivos), SQM (D&A informada casi nula).
- CCU, Andina, CMPC y Copec usan un **FCFF simplificado** (flujo base × crecimiento), no la proyección
  de ingresos, márgenes, CAPEX y capital de trabajo que pide la especificación.
- Solo Enel Chile y Falabella usan la proyección por drivers.
- La matriz de sensibilidad no marca la celda base.
- La beta (R² bajo) se reemplaza por 1,0 por defecto; la capitalización puede faltar si no hay número de acciones.

## Próximas etapas, en orden
1. **Datos oficiales:** importar EEFF CMF por la vía manual para completar D&A e historia. Desbloquea los DCF.
2. **DCF por drivers para todos** los no financieros, ya con datos completos.
3. Verificar RUT, CAGR e IPC; selector de comparables.
4. DDM para bancos.
5. IA opcional.

## Otros
- La carpeta no es un repositorio git.
- Los `backend/scan*.py` son scripts de diagnóstico sueltos; candidatos a borrar.
- El frontend no tiene pruebas; hoy se controla con `npm run build`.
