import io
import xml.etree.ElementTree as ET
from datetime import datetime
from xml.etree.ElementTree import Element, SubElement
import streamlit as st

def text(parent, tag, value):
    element = SubElement(parent, tag)
    element.text = str(value)
    return element

def number(value, digits=7):
    result = f"{float(value):.{digits}f}".rstrip("0").rstrip(".")
    return "0" if result in ("", "-0") else result

def read_kypcb(file_obj):
    root = ET.parse(file_obj).getroot()
    board_element = root.find("board")

    if board_element is None:
        board = {"name": "UNKNOWN", "w": 0, "h": 0}
    else:
        board = {
            "name": board_element.get("name", "UNKNOWN"),
            "w": float(board_element.get("w", "0")),
            "h": float(board_element.get("h", "0")),
        }

    components = []
    for element in root.findall(".//components/component"):
        reference = element.get("name", "")
        part = element.get("part", "")

        if reference and part:
            components.append({
                "reference": reference,
                "part": part,
                "x": float(element.get("x", "0")),
                "y": float(element.get("y", "0")),
                "rotation": element.get("rot", "0"),
            })

    fiducials = []
    for element in root.findall(".//fiducials/component"):
        fiducials.append({
            "name": element.get("name", ""),
            "x": float(element.get("x", "0")),
            "y": float(element.get("y", "0")),
        })

    return {
        "board": board,
        "components": components,
        "fiducials": fiducials,
    }

def build_iss(data):
    board = data["board"]
    components = data["components"]
    fiducials = data["fiducials"]

    parts = []
    for component in components:
        if component["part"] not in parts:
            parts.append(component["part"])

    root = Element("productionProgram")

    # ========================================================
    # HEADER DATA
    # ========================================================
    header = SubElement(root, "headerData")
    text(header, "targetMachine", "ISS")
    text(header, "editMachine", "ISS")
    text(header, "lastEdit", datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))
    text(header, "lastOptimized", "0001-01-01T00:00:00")

    line = SubElement(header, "lineConfiguration")
    line_name = SubElement(line, "lineName", {"id": "0"})
    line_name.text = "Aegis"

    SubElement(header, "headPwb", {"total": "1", "completion": "0"})
    SubElement(header, "headPlacement", {"total": str(len(components)), "completion": "0"})
    SubElement(header, "headComponent", {"total": str(len(parts)), "completion": "0"})

    # ========================================================
    # CORE / PWB DATA
    # ========================================================
    core = SubElement(root, "core")
    pwb = SubElement(core, "pwbData")
    text(pwb, "pwbId", board["name"])
    basic = SubElement(pwb, "pwbBasic")

    for tag, value in (
        ("referenceSide", "FRONT"),
        ("transferDirection", "LTOR"),
        ("referenceType", "SHAPE"),
        ("circuitType", "STANDARD"),
        ("bocMarkSelect", "ALL"),
        ("markRecognition", "GRAYSCALE"),
        ("badMarkType", "STANDARD"),
        ("badMarkRecognition", "POSITIVE"),
    ):
        text(basic, tag, value)

    configuration = SubElement(pwb, "pwbConfiguration")
    SubElement(configuration, "outline", {"x": number(board["w"], 4), "y": number(board["h"], 4)})
    SubElement(configuration, "pwbThick", {"thick": "1.6"})
    SubElement(configuration, "backHeight", {"height": "37.0"})
    SubElement(configuration, "pwbHeight", {"height": "0"})

    # ========================================================
    # CONFIGURACION DE CIRCUITOS
    # ========================================================
    circuits = SubElement(pwb, "circuitConfigurationData")
    circuit_values = (("USE", "A", "NOUSE"), ("NOUSE", "B", "NOUSE"))

    for index, values in enumerate(circuit_values):
        use, circuit_id, boc_type = values
        circuit = SubElement(circuits, "circuitConfiguration", {"index": str(index)})
        text(circuit, "circuitUse", use)
        text(circuit, "circuitId", circuit_id)
        text(circuit, "circuitConfiguration", "SINGLE")
        text(circuit, "bocMarkType", boc_type)
        SubElement(circuit, "circuitOutline", {"x": "0", "y": "0"})
        SubElement(circuit, "referencePosition")

    # ========================================================
    # CORE / PLACEMENT DATA
    # ========================================================
    placements = SubElement(core, "placementData")
    for index, component in enumerate(components):
        placement = SubElement(placements, "placement", {"index": str(index)})
        text(placement, "placementId", component["reference"])
        text(placement, "baseCircuitId", "A")
        text(placement, "componentName", component["part"])
        SubElement(placement, "placementPosition", {
            "x": number(component["x"]),
            "y": number(component["y"]),
            "rangeOver": "False",
        })
        SubElement(placement, "placementAngle", {"angle": component["rotation"]})
        attribute = SubElement(placement, "attribute")
        SubElement(attribute, "skip", {"placement": "NO", "adhesive": "YES"})

    # ========================================================
    # CORE / COMPONENT DATA
    # ========================================================
    component_data = SubElement(core, "componentData")
    for index, part in enumerate(parts):
        component = SubElement(component_data, "component", {"index": str(index)})
        basic = SubElement(component, "componentBasic")
        text(basic, "componentName", part)
        text(basic, "comment", "")
        SubElement(basic, "componentSize", {"witdh": "0", "length": "0", "height": "0"})
        SubElement(basic, "connecterHeight", {"height": "0"})
        leads = SubElement(component, "leadInformation")
        text(leads, "leadPitch", "0")
        for side in ("bottom", "top", "right", "left"):
            side_element = SubElement(leads, side)
            SubElement(side_element, "leadSize")
            SubElement(side_element, "leadLackedData")

    # ========================================================
    # MODEL
    # ========================================================
    model = SubElement(root, "model")
    model_pwb = SubElement(model, "pwbData")
    text(model_pwb, "pwbId", board["name"])
    model_basic = SubElement(model_pwb, "pwbBasic")
    for tag in ("pwbMaterial", "vacuumTable", "traceability"):
        text(model_basic, tag, "")

    model_config = SubElement(model_pwb, "pwbConfiguration")
    SubElement(model_config, "pwbLayoutOffset", {"x": "0", "y": "0"})
    SubElement(model_config, "referencePosition", {"x": "0", "y": "0"})
    SubElement(model_config, "clampOffset", {"y": "0"})

    model_circuits = SubElement(model_pwb, "circuitConfigurationData")
    for index, circuit_id in enumerate(("A", "B")):
        circuit = SubElement(model_circuits, "circuitConfiguration", {"index": str(index)})
        text(circuit, "circuitId", circuit_id)
        SubElement(circuit, "circuitLayoutOffset", {"x": "0", "y": "0"})

    model_placements = SubElement(model, "placementData")
    for index, component in enumerate(components):
        placement = SubElement(model_placements, "placement", {"index": str(index)})
        text(placement, "placementId", component["reference"])
        attribute = SubElement(placement, "attribute")
        SubElement(attribute, "action", {"placement": "PLACE", "adhesive": "NOADHESIVE"})

    model_components = SubElement(model, "componentData")
    for index, part in enumerate(parts):
        component = SubElement(model_components, "component", {"index": str(index)})
        basic = SubElement(component, "componentBasic")
        text(basic, "componentName", part)
        text(basic, "componentType", "")
        package_data = SubElement(component, "packageData")
        text(package_data, "package", "Tape")
        centering = SubElement(component, "centering")
        qfn = SubElement(centering, "qfndata")
        SubElement(qfn, "baseStyle")
        SubElement(qfn, "landShape")
        bga = SubElement(centering, "bgadata")
        SubElement(bga, "baseStyle")
        SubElement(bga, "ballPattern")
        SubElement(bga, "UserPatternName")
        SubElement(bga, "peripheral")
        SubElement(component, "deliveryDate")

    SubElement(model, "userBallPatternData")

    # ========================================================
    # MACHINE / FIDUCIALES
    # ========================================================
    machine = SubElement(root, "machine")
    boc_data = SubElement(machine, "bocMarkData")
    circuit = SubElement(boc_data, "circuitData", {"index": "0"})
    boc_mark = SubElement(circuit, "bocMark", {"no": "0"})
    text(boc_mark, "markType", "BOC" if fiducials else "NOUSE")
    text(boc_mark, "markName", "#")
    text(boc_mark, "solderType", "standard")
    SubElement(boc_mark, "effectiveCount", {"count": str(len(fiducials))})

    fiducial_data = SubElement(boc_mark, "fiducialMarkData")
    for index, fiducial in enumerate(fiducials):
        mark = SubElement(fiducial_data, "fiducialMark", {"index": str(index)})
        text(mark, "markName", fiducial["name"] or f"Mark{index + 1}")
        SubElement(mark, "markPosition", {
            "x": number(fiducial["x"]),
            "y": number(fiducial["y"]),
        })

    return ET.ElementTree(root)

def generate_iss_bytes(tree):
    buffer = io.BytesIO()
    tree.write(buffer, encoding="utf-8", xml_declaration=True)
    content = buffer.getvalue().decode("utf-8")
    content = content.replace("\r", "").replace("\n", "")
    return content.encode("utf-8")

def convert(file_obj, log_func):
    data = read_kypcb(file_obj)
    components = data["components"]
    fiducials = data["fiducials"]

    log_func(f"PCB: {data['board']['name']}")
    log_func(f"Componentes encontrados: {len(components)}")
    log_func("Rotaciones: se conservan sin modificar")
    log_func(f"Fiduciales encontrados: {len(fiducials)}")

    for fiducial in fiducials:
        log_func(f"  {fiducial['name']}: X={fiducial['x']:g} mm, Y={fiducial['y']:g} mm")

    tree = build_iss(data)
    iss_bytes = generate_iss_bytes(tree)
    size_kb = len(iss_bytes) / 1024

    log_func(f"Conversión completada: {size_kb:.1f} KB")

    stats = {
        "components": len(components),
        "parts": len({item["part"] for item in components}),
        "rotations": len(components),
        "fiducials": len(fiducials),
        "size": size_kb,
    }
    return iss_bytes, stats

# ========================================================
# STREAMLIT UI
# ========================================================
def main():
    st.set_page_config(page_title="Conversor KYPcb a ISS", layout="centered", page_icon="⚙️")

    st.title("Conversor KYPcb -> ISS")
    st.caption("KohYoung AOI -> ISS/Aegis SMT")

    st.markdown("---")

    uploaded_file = st.file_uploader("Sube tu archivo KYPcb", type=["kypcb", "xml"])

    if uploaded_file is not None:
        if st.button("Convertir Archivo", type="primary"):
            logs = []
            def logger(message):
                logs.append(message)

            try:
                iss_bytes, stats = convert(uploaded_file, logger)
                st.success("¡Conversión terminada con éxito!")

                # Mostrar estadísticas
                cols = st.columns(5)
                cols[0].metric("Placements", stats["components"])
                cols[1].metric("Partes", stats["parts"])
                cols[2].metric("Rotaciones", stats["rotations"])
                cols[3].metric("Fiduciales", stats["fiducials"])
                cols[4].metric("Tamaño", f"{stats['size']:.1f} KB")

                # Mostrar logs
                st.subheader("Registro y coordenadas")
                st.code("\n".join(logs), language="text")

                # Botón de descarga
                output_filename = uploaded_file.name.rsplit('.', 1)[0] + ".iss"
                st.download_button(
                    label="⬇️ Descargar archivo ISS",
                    data=iss_bytes,
                    file_name=output_filename,
                    mime="application/xml"
                )

            except ET.ParseError as e:
                st.error(f"Error XML: El archivo KYPcb no es válido.\nDetalles: {e}")
            except Exception as e:
                st.error(f"Ocurrió un error inesperado:\n{e}")

if __name__ == "__main__":
    main()
