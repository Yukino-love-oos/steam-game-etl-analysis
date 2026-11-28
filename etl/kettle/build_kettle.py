"""生成 Steam 项目的 Kettle 转换文件。

脚本复用 Kettle 9 的 XML 结构，把字段、表和数据库连接替换为 Steam 项目的配置，
输出 Excel 输入、MySQL 到 MySQL、Switch/Case 三类转换。
"""

from __future__ import annotations

import copy
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[2]
KETTLE_DIR = PROJECT_ROOT / "etl" / "kettle"
EXPORT_DIR = PROJECT_ROOT / "data" / "exports"
# 仅在重新生成 ktr 时需要；仓库已附带 ktr/kjb，日常运行不需要模板。
SAMPLE_DIR = Path(os.getenv("KETTLE_TEMPLATE_DIR", str(KETTLE_DIR / "templates")))

CONNECTION_NAME = "steam_mysql"
DB_STAGE = "steam_stage"


def load_sample(filename: str) -> ET.ElementTree:
    path = SAMPLE_DIR / filename
    if not path.exists():
        raise FileNotFoundError(
            f"找不到 Kettle 模板：{path}。请设置 KETTLE_TEMPLATE_DIR，或直接使用仓库自带的 ktr/kjb。"
        )
    return ET.parse(path)


def set_connection(root: ET.Element, database: str = DB_STAGE) -> None:
    host = os.getenv("KETTLE_DB_HOST", "127.0.0.1")
    port = os.getenv("KETTLE_DB_PORT", "3306")
    user = os.getenv("KETTLE_DB_USER", "root")
    password = os.getenv("KETTLE_DB_PASSWORD", "")

    conn = root.find("connection")
    if conn is None:
        raise RuntimeError("转换文件缺少 connection 节点")
    conn.find("name").text = CONNECTION_NAME
    conn.find("server").text = host
    conn.find("type").text = "MYSQL"
    conn.find("access").text = "Native"
    conn.find("database").text = database
    conn.find("port").text = port
    conn.find("username").text = user
    conn.find("password").text = password
    for attr in conn.findall("attributes/attribute"):
        if attr.find("code").text == "PORT_NUMBER":
            attr.find("attribute").text = port


def specs_for_game_excel() -> list[tuple[str, str, str, str, str]]:
    return [
        ("app_id", "Number", "15", "0", "#"),
        ("title", "String", "-1", "-1", ""),
        ("type", "String", "-1", "-1", ""),
        ("release_date", "Date", "-1", "-1", "yyyy-MM-dd"),
        ("price", "Number", "15", "2", "0.00"),
        ("discount", "Number", "10", "0", "#"),
        ("review_score", "Number", "15", "2", "0.00"),
        ("review_count", "Number", "15", "0", "#"),
        ("metascore", "Number", "10", "0", "#"),
        ("platforms", "String", "-1", "-1", ""),
        ("short_description", "String", "-1", "-1", ""),
        ("developer_name", "String", "-1", "-1", ""),
        ("publisher_name", "String", "-1", "-1", ""),
        ("source_url", "String", "-1", "-1", ""),
        ("crawl_time", "Date", "-1", "-1", "yyyy-MM-dd'T'HH:mm:ss"),
        ("batch_id", "String", "-1", "-1", ""),
    ]


def make_field_element(spec: tuple[str, str, str, str, str]) -> ET.Element:
    name, ktype, length, precision, fmt = spec
    field = ET.Element("field")
    for tag, text in [
        ("name", name),
        ("type", ktype),
        ("length", length),
        ("precision", precision),
        ("trim_type", "none"),
        ("repeat", "N"),
        ("format", fmt),
        ("currency", ""),
        ("decimal", ""),
        ("group", ""),
    ]:
        ET.SubElement(field, tag).text = text
    return field


def make_value_meta(spec: tuple[str, str, str, str, str]) -> ET.Element:
    name, ktype, length, precision, fmt = spec
    meta = ET.Element("value-meta")
    for tag, text in [
        ("type", ktype),
        ("storagetype", "normal"),
        ("name", name),
        ("length", length),
        ("precision", precision),
        ("origin", "表输入"),
        ("comments", name),
        ("conversion_Mask", fmt if ktype in ("Number", "BigNumber") else ""),
        ("decimal_symbol", "."),
        ("grouping_symbol", ","),
        ("currency_symbol", ""),
        ("trim_type", "none"),
        ("case_insensitive", "N"),
        ("collator_disabled", "Y"),
        ("collator_strength", "0"),
        ("sort_descending", "N"),
        ("output_padding", "N"),
        ("date_format_lenient", "N"),
        ("date_format_locale", "zh_CN"),
        ("date_format_timezone", "Asia/Shanghai"),
        ("lenient_string_to_number", "N"),
    ]:
        ET.SubElement(meta, tag).text = text
    return meta


def replace_excel_fields(step: ET.Element, specs: Iterable[tuple[str, str, str, str, str]]) -> None:
    fields = step.find("fields")
    if fields is None:
        fields = ET.SubElement(step, "fields")
    fields.clear()
    for spec in specs:
        fields.append(make_field_element(spec))


def build_game_excel_to_mysql() -> None:
    tree = load_sample("excel_to_mysql_kettle_local_2026lxy.ktr")
    root = tree.getroot()
    root.find("info/name").text = "ktr_01_game_excel_to_mysql"
    set_connection(root)

    excel = next(step for step in root.findall("step") if step.find("type").text == "ExcelInput")
    excel.find("file/name").text = str(EXPORT_DIR / "game_master.xlsx")
    excel.find("sheets/sheet/name").text = "games"
    replace_excel_fields(excel, specs_for_game_excel())

    table = next(step for step in root.findall("step") if step.find("type").text == "TableOutput")
    table.find("connection").text = CONNECTION_NAME
    table.find("table").text = "excel_game_master"
    table.find("truncate").text = "Y"
    table.find("specify_fields").text = "N"

    ET.indent(tree, space="  ")
    tree.write(KETTLE_DIR / "ktr_01_game_excel_to_mysql.ktr", encoding="UTF-8", xml_declaration=True)


def build_game_mysql_to_mysql() -> None:
    tree = load_sample("mysql_to_mysql_kettle_local.ktr")
    root = tree.getroot()
    root.find("info/name").text = "ktr_02_game_mysql_to_mysql"
    set_connection(root)

    sql = """SELECT
  app_id, title, `type`, release_date, price, discount, review_score, review_count,
  metascore, platforms, short_description, developer_name, publisher_name,
  source_url, crawl_time, batch_id,
  CASE
    WHEN price = 0 THEN '免费'
    WHEN price < 20 THEN '0-20'
    WHEN price < 50 THEN '20-50'
    WHEN price < 100 THEN '50-100'
    ELSE '100+'
  END AS price_band,
  CASE
    WHEN discount = 0 THEN '无折扣'
    WHEN discount < 20 THEN '1-19%'
    WHEN discount < 50 THEN '20-49%'
    WHEN discount < 75 THEN '50-74%'
    ELSE '75%+'
  END AS discount_band
FROM steam_stage.excel_game_master
ORDER BY app_id
"""
    table_input = next(step for step in root.findall("step") if step.find("type").text == "TableInput")
    table_input.find("connection").text = CONNECTION_NAME
    table_input.find("sql").text = sql
    meta = table_input.find("row-meta")
    if meta is None:
        meta = ET.SubElement(table_input, "row-meta")
    meta.clear()
    specs = [
        ("app_id", "Integer", "15", "0", "#"),
        ("title", "String", "-1", "-1", ""),
        ("type", "String", "-1", "-1", ""),
        ("release_date", "Date", "-1", "-1", ""),
        ("price", "BigNumber", "15", "2", "#,##0.00"),
        ("discount", "Integer", "10", "0", "#"),
        ("review_score", "BigNumber", "15", "2", "#,##0.00"),
        ("review_count", "Integer", "15", "0", "#"),
        ("metascore", "Integer", "10", "0", "#"),
        ("platforms", "String", "-1", "-1", ""),
        ("short_description", "String", "-1", "-1", ""),
        ("developer_name", "String", "-1", "-1", ""),
        ("publisher_name", "String", "-1", "-1", ""),
        ("source_url", "String", "-1", "-1", ""),
        ("crawl_time", "Timestamp", "0", "-1", ""),
        ("batch_id", "String", "-1", "-1", ""),
        ("price_band", "String", "20", "-1", ""),
        ("discount_band", "String", "20", "-1", ""),
    ]
    for spec in specs:
        meta.append(make_value_meta(spec))

    table_output = next(step for step in root.findall("step") if step.find("type").text == "TableOutput")
    table_output.find("connection").text = CONNECTION_NAME
    table_output.find("table").text = "clean_game_master"
    table_output.find("truncate").text = "Y"
    table_output.find("specify_fields").text = "N"

    ET.indent(tree, space="  ")
    tree.write(KETTLE_DIR / "ktr_02_game_mysql_to_mysql.ktr", encoding="UTF-8", xml_declaration=True)


def build_game_switch_case() -> None:
    tree = load_sample("switch_case_kettle_local.ktr")
    root = tree.getroot()
    root.find("info/name").text = "ktr_03_game_switch_case"
    set_connection(root)

    sql = """SELECT
  app_id, title, price, discount, price_band, review_count, release_date
FROM steam_stage.clean_game_master
ORDER BY price_band, app_id
"""
    table_input = next(step for step in root.findall("step") if step.find("type").text == "TableInput")
    table_input.find("connection").text = CONNECTION_NAME
    table_input.find("sql").text = sql
    meta = table_input.find("row-meta")
    if meta is None:
        meta = ET.SubElement(table_input, "row-meta")
    meta.clear()
    specs = [
        ("app_id", "Integer", "15", "0", "#"),
        ("title", "String", "-1", "-1", ""),
        ("price", "BigNumber", "15", "2", "#,##0.00"),
        ("discount", "Integer", "10", "0", "#"),
        ("price_band", "String", "20", "-1", ""),
        ("review_count", "Integer", "15", "0", "#"),
        ("release_date", "Date", "-1", "-1", ""),
    ]
    for spec in specs:
        meta.append(make_value_meta(spec))

    switch = next(step for step in root.findall("step") if step.find("type").text == "SwitchCase")
    switch.find("fieldname").text = "price_band"
    switch.find("use_contains").text = "N"
    switch.find("case_value_type").text = "String"
    cases = switch.find("cases")
    if cases is None:
        cases = ET.SubElement(switch, "cases")
    cases.clear()

    template_output = next(step for step in root.findall("step") if step.find("type").text == "ExcelOutput")
    output_specs = [
        ("免费", "free", "免费"),
        ("0-20", "0_20", "0-20"),
        ("20-50", "20_50", "20-50"),
        ("50-100", "50_100", "50-100"),
        ("100+", "100_plus", "100以上"),
    ]
    outputs: list[tuple[str, ET.Element]] = []
    for case_value, suffix, sheet_name in output_specs:
        output = copy.deepcopy(template_output)
        step_name = f"输出_{suffix}"
        output.find("name").text = step_name
        output.find("file/name").text = str(EXPORT_DIR / f"kettle_price_band_{suffix}")
        output.find("file/extention").text = "xls"
        output.find("file/sheetname").text = sheet_name
        output.find("file/create_parent_folder").text = "Y"
        output.find("append").text = "N"
        fields = output.find("fields")
        fields.clear()
        for spec in [
            ("app_id", "Integer", "15", "0", "#"),
            ("title", "String", "255", "-1", ""),
            ("price", "BigNumber", "15", "2", "#,##0.00"),
            ("discount", "Integer", "10", "0", "#"),
            ("price_band", "String", "20", "-1", ""),
            ("review_count", "Integer", "15", "0", "#"),
            ("release_date", "Date", "-1", "-1", ""),
        ]:
            field = ET.SubElement(fields, "field")
            for tag, text in [
                ("name", spec[0]),
                ("type", spec[1]),
                ("format", spec[4]),
            ]:
                ET.SubElement(field, tag).text = text
        outputs.append((step_name, output))
        case = ET.SubElement(cases, "case")
        ET.SubElement(case, "value").text = case_value
        ET.SubElement(case, "target_step").text = step_name

    for step in list(root.findall("step")):
        if step.find("type").text == "ExcelOutput":
            root.remove(step)
    for _, output in outputs:
        root.append(output)

    order = root.find("order")
    if order is None:
        order = ET.SubElement(root, "order")
    order.clear()
    for from_step, to_step in [("表输入", "Switch / case")] + [("Switch / case", name) for name, _ in outputs]:
        hop = ET.SubElement(order, "hop")
        ET.SubElement(hop, "from").text = from_step
        ET.SubElement(hop, "to").text = to_step
        ET.SubElement(hop, "enabled").text = "Y"

    ET.indent(tree, space="  ")
    tree.write(KETTLE_DIR / "ktr_03_game_switch_case.ktr", encoding="UTF-8", xml_declaration=True)


def build_job() -> None:
    tree = ET.parse(SAMPLE_DIR / ".." / "data-integration" / "samples" / "jobs" / "arguments" / "Set arguments on a transformation.kjb")
    root = tree.getroot()
    root.find("name").text = "kjb_steam_etl"
    entries = root.find("entries")
    start = next(entry for entry in entries.findall("entry") if entry.find("type").text == "SPECIAL")
    template = next(entry for entry in entries.findall("entry") if entry.find("type").text == "TRANS")
    for entry in list(entries.findall("entry")):
        entries.remove(entry)
    start.find("nr").text = "0"
    entries.append(start)

    steps = [
        ("ktr_01_game_excel_to_mysql.ktr", "Excel→MySQL 入暂存"),
        ("ktr_02_game_mysql_to_mysql.ktr", "MySQL→MySQL 清洗"),
        ("ktr_03_game_switch_case.ktr", "Switch/Case 价格带拆分"),
    ]
    names = []
    for index, (filename, description) in enumerate(steps, start=1):
        entry = copy.deepcopy(template)
        entry.find("name").text = filename
        entry.find("description").text = description
        entry.find("filename").text = "${Internal.Job.Filename.Directory}/" + filename
        entry.find("nr").text = str(index)
        entry.find("xloc").text = str(180 + index * 120)
        entry.find("yloc").text = "129"
        entries.append(entry)
        names.append(filename)

    hops = root.find("hops")
    hops.clear()
    chain = ["START"] + names
    for index, (from_step, to_step) in enumerate(zip(chain, chain[1:])):
        hop = ET.SubElement(hops, "hop")
        ET.SubElement(hop, "from").text = from_step
        ET.SubElement(hop, "to").text = to_step
        ET.SubElement(hop, "from_nr").text = str(index)
        ET.SubElement(hop, "to_nr").text = str(index + 1)
        ET.SubElement(hop, "enabled").text = "Y"
        ET.SubElement(hop, "evaluation").text = "Y"
        ET.SubElement(hop, "unconditional").text = "Y"

    ET.indent(tree, space="  ")
    tree.write(KETTLE_DIR / "kjb_steam_etl.kjb", encoding="UTF-8", xml_declaration=True)


def main() -> None:
    KETTLE_DIR.mkdir(parents=True, exist_ok=True)
    build_game_excel_to_mysql()
    build_game_mysql_to_mysql()
    build_game_switch_case()
    build_job()
    print(f"Kettle 转换与作业已生成: {KETTLE_DIR}")


if __name__ == "__main__":
    main()
