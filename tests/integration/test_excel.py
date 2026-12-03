"""Integration tests for Excel template, preview, atomic import, security, and reconciled export."""

from __future__ import annotations

import zipfile
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import load_workbook

from la_materia.application.container import AppContainer
from la_materia.shared.exceptions import ExcelImportError


def test_excel_template_valid_import_reconciled_export_and_formula_neutralization(
    tmp_path: Path,
) -> None:
    app = AppContainer.create(custom_data_dir=tmp_path / "data", acquire_lock=False)
    try:
        admin = app.auth.create_first_admin("admin", "Admin Test", "StrongPass123!")

        # 1. Generate official template and populate valid reference case
        tpl_path = tmp_path / "plantilla.xlsx"
        app.excel.create_template(tpl_path)
        assert tpl_path.exists()

        wb = load_workbook(tpl_path)
        wb["Proveedores"].append(
            ["PROV-XL", "Proveedor Excel", "Chile", "Ana", "ana@example.com", "", "Obs"]
        )
        wb["Productos"].append(
            ["SKU-A", "Producto A", "Desc A", "Cat 1", "unidad", 1.0, "kg", 0.01, "m3"]
        )
        wb["Productos"].append(
            ["SKU-B", "Producto B", "Desc B", "Cat 1", "unidad", 2.0, "kg", 0.02, "m3"]
        )
        wb["Importaciones"].append(
            ["IMP-XL-01", "PROV-XL", "REF-XL", "2026-12-01", "", "USD", 900, "Carga Excel"]
        )
        wb["Lineas"].append(
            ["IMP-XL-01", "SKU-A", "LOTE-A", 10, 5, "USD", 900, "2026-12-01", 1.0, "kg", 0.01, "m3"]
        )
        wb["Lineas"].append(
            [
                "IMP-XL-01",
                "SKU-B",
                "LOTE-B",
                20,
                10,
                "USD",
                900,
                "2026-12-01",
                2.0,
                "kg",
                0.02,
                "m3",
            ]
        )
        wb["Gastos"].append(
            [
                "IMP-XL-01",
                "FLETE",
                "Flete Marítimo",
                25000,
                "CLP",
                1,
                "2026-12-01",
                "F-1",
                "SI",
                "VALOR",
                "TODOS",
            ]
        )
        wb["Gastos"].append(
            [
                "IMP-XL-01",
                "TRANSPORTE",
                "Camión",
                9000,
                "CLP",
                1,
                "2026-12-01",
                "T-1",
                "SI",
                "CANTIDAD",
                "TODOS",
            ]
        )
        wb.save(tpl_path)

        # 2. Preview & Commit transactionally
        preview = app.excel.preview_import(tpl_path)
        assert preview.is_valid is True, f"Unexpected errors: {preview.errors}"
        assert preview.counts["Proveedores"] == 1
        assert preview.counts["Productos"] == 2
        assert preview.counts["Importaciones"] == 1
        assert preview.counts["Lineas"] == 2
        assert preview.counts["Gastos"] == 2

        report = app.excel.commit_import(admin, preview)
        assert report.imports_created == 1
        assert report.lines_created == 2
        assert report.expenses_created == 2

        # 3. Calculate imported operation and verify exact reconciliation
        ops = app.imports.list_operations()
        assert len(ops) == 1
        ver = app.imports.calculate_operation(admin, ops[0].id)
        assert ver.grand_total_cost_clp == Decimal("259000")
        assert ver.is_reconciled is True

        # 4. Export import & catalogs and verify reconciled totals + formula neutralization (RNF-07)
        app.suppliers.create_supplier(admin, "PROV-INJ", "=CMD|' /C calc'!A0", "Chile")
        export_imp_path = tmp_path / "export_imp.xlsx"
        app.excel.export_import_operation(admin, ops[0].id, export_imp_path)
        exp_wb = load_workbook(export_imp_path, data_only=True)
        assert {"Resumen", "Costos_Lineas", "Consolidado_SKU", "Distribucion_Gastos"} <= set(
            exp_wb.sheetnames
        )

        # Verify total row in Costos_Lineas reconciles with grand total $259.000
        lines_ws = exp_wb["Costos_Lineas"]
        total_row_val = lines_ws.cell(row=4, column=12).value
        assert Decimal(str(total_row_val)) == Decimal("259000")

        cat_path = tmp_path / "export_catalogs.xlsx"
        app.excel.export_catalogs(admin, cat_path)
        cat_wb = load_workbook(cat_path, data_only=False)
        exported_names = [
            cat_wb["Proveedores"].cell(row=r, column=2).value
            for r in range(2, cat_wb["Proveedores"].max_row + 1)
        ]
        assert any(isinstance(v, str) and v.startswith("'=CMD") for v in exported_names)
    finally:
        app.close()


def test_excel_invalid_workbook_blocks_partial_import_and_rejects_macros(tmp_path: Path) -> None:
    app = AppContainer.create(custom_data_dir=tmp_path / "data", acquire_lock=False)
    try:
        admin = app.auth.create_first_admin("admin", "Admin Test", "StrongPass123!")

        bad_path = tmp_path / "bad.xlsx"
        app.excel.create_template(bad_path)
        wb = load_workbook(bad_path)
        # Valid supplier, but invalid line referencing nonexistent SKU & negative quantity
        wb["Proveedores"].append(["PROV-OK", "Proveedor Bueno", "CL", "", "", "", ""])
        wb["Importaciones"].append(["IMP-BAD", "PROV-OK", "", "2026-12-01", "", "USD", 900, ""])
        wb["Lineas"].append(
            ["IMP-BAD", "SKU-MISSING", "L1", -5, 10, "USD", 900, "", "", "", "", ""]
        )
        wb.save(bad_path)

        preview = app.excel.preview_import(bad_path)
        assert preview.is_valid is False
        assert any(e.sheet == "Lineas" and e.row == 2 and e.column == "sku" for e in preview.errors)
        assert any(
            e.sheet == "Lineas" and e.row == 2 and e.column == "cantidad" for e in preview.errors
        )

        with pytest.raises(ExcelImportError):
            app.excel.commit_import(admin, preview)

        # Ensure zero partial persistence (PROV-OK must NOT have been inserted!)
        assert app.suppliers.list_suppliers() == []

        # Macro-containing archive rejected
        macro_path = tmp_path / "fake_macro.xlsx"
        with zipfile.ZipFile(macro_path, "w") as zf:
            zf.writestr("xl/vbaProject.bin", b"fake macro bytes")
        macro_preview = app.excel.preview_import(macro_path)
        assert macro_preview.is_valid is False
        assert any("macros" in e.reason.lower() for e in macro_preview.errors)
    finally:
        app.close()
