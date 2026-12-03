import React, { useState, useEffect, useCallback } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import api, { BASE_URL } from "../api";

function formatDateLabel(iso) {
    if (!iso) return "—";
    const [y, m, d] = iso.split("-").map(Number);
    if (!y || !m || !d) return iso;
    const dt = new Date(y, m - 1, d);
    return dt.toLocaleDateString("es-AR", { weekday: "short", day: "2-digit", month: "short" });
}

function DiffBadge({ value }) {
    if (value === null || value === undefined) {
        return <span style={{ color: "#94a3b8", fontSize: "0.78rem" }}>Pendiente</span>;
    }
    const color = value === 0 ? "#16a34a" : value > 0 ? "#2563eb" : "#dc2626";
    const bg = value === 0 ? "#dcfce7" : value > 0 ? "#dbeafe" : "#fee2e2";
    const sign = value > 0 ? `+${value}` : `${value}`;
    return (
        <span style={{
            background: bg,
            color,
            borderRadius: 999,
            padding: "2px 10px",
            fontSize: "0.78rem",
            fontWeight: 800,
            display: "inline-block",
        }}>
            {sign}
        </span>
    );
}

export default function AsistenciaReal() {
    const navigate = useNavigate();
    const [searchParams] = useSearchParams();
    const initialEmpresaId = searchParams.get("empresa_id") || "";
    const initialFechaEventoId = searchParams.get("fecha_evento_id") || "";

    const [tab, setTab] = useState(initialEmpresaId ? "empresa" : "noches");
    const [empresas, setEmpresas] = useState([]);
    const [eventos, setEventos] = useState([]);

    // Tab Noches
    const [filtros, setFiltros] = useState({ desde: "", hasta: "", tipo: "DISCO", eventoId: "" });
    const [noches, setNoches] = useState([]);
    const [loadingNoches, setLoadingNoches] = useState(false);
    const [selectedFeId, setSelectedFeId] = useState(initialFechaEventoId ? Number(initialFechaEventoId) : null);
    const [detalleNoche, setDetalleNoche] = useState(null);
    const [loadingDetalle, setLoadingDetalle] = useState(false);

    // Tab Empresa
    const [empresaIdSel, setEmpresaIdSel] = useState(initialEmpresaId);
    const [soloDiscos, setSoloDiscos] = useState(true);
    const [compEmpresa, setCompEmpresa] = useState(null);
    const [loadingEmp, setLoadingEmp] = useState(false);

    // Modal Carga / Edición Manual
    const [modalOpen, setModalOpen] = useState(false);
    const [editRegistroId, setEditRegistroId] = useState(null);
    const [form, setForm] = useState({
        fecha_evento_id: "",
        empresa_id: "",
        empresa_nombre_raw: "",
        estudiantes_reales: 0,
        padres_reales: 0,
        staff_reales: 0,
        total_real: "",
        firmado_por: "",
        observaciones: "",
    });
    const [saving, setSaving] = useState(false);

    useEffect(() => {
        Promise.all([api.get("/empresas/"), api.get("/eventos/")]).then(([emRes, evRes]) => {
            setEmpresas(emRes.data || []);
            setEventos(evRes.data || []);
        }).catch(console.error);
    }, []);

    const cargarNoches = useCallback(async () => {
        setLoadingNoches(true);
        try {
            const params = { tipo: filtros.tipo || "DISCO" };
            if (filtros.desde) params.desde = filtros.desde;
            if (filtros.hasta) params.hasta = filtros.hasta;
            if (filtros.eventoId) params.evento_id = filtros.eventoId;
            const res = await api.get("/asistencias-reales/noches", { params });
            setNoches(res.data || []);
        } catch (err) {
            console.error(err);
        } finally {
            setLoadingNoches(false);
        }
    }, [filtros]);

    const cargarDetalleNoche = useCallback(async (feId) => {
        if (!feId) return;
        setLoadingDetalle(true);
        try {
            const res = await api.get(`/asistencias-reales/fecha/${feId}`);
            setDetalleNoche(res.data);
        } catch (err) {
            console.error(err);
        } finally {
            setLoadingDetalle(false);
        }
    }, []);

    const cargarCompEmpresa = useCallback(async (empId) => {
        if (!empId) {
            setCompEmpresa(null);
            return;
        }
        setLoadingEmp(true);
        try {
            const res = await api.get(`/asistencias-reales/empresa/${empId}`, {
                params: { solo_discos: soloDiscos },
            });
            setCompEmpresa(res.data);
        } catch (err) {
            console.error(err);
        } finally {
            setLoadingEmp(false);
        }
    }, [soloDiscos]);

    useEffect(() => {
        cargarNoches();
    }, [cargarNoches]);

    useEffect(() => {
        if (selectedFeId) cargarDetalleNoche(selectedFeId);
    }, [selectedFeId, cargarDetalleNoche]);

    useEffect(() => {
        if (empresaIdSel) cargarCompEmpresa(empresaIdSel);
    }, [empresaIdSel, cargarCompEmpresa]);

    const abrirModalNuevo = (feId, empresaObj = null) => {
        setEditRegistroId(null);
        setForm({
            fecha_evento_id: feId || selectedFeId || "",
            empresa_id: empresaObj?.empresa_id ? String(empresaObj.empresa_id) : "",
            empresa_nombre_raw: empresaObj?.empresa_nombre || "",
            estudiantes_reales: 0,
            padres_reales: 0,
            staff_reales: 0,
            total_real: "",
            firmado_por: "",
            observaciones: "",
        });
        setModalOpen(true);
    };

    const abrirModalEditar = (feId, reg, empNombre = "") => {
        setEditRegistroId(reg.id);
        setForm({
            fecha_evento_id: feId,
            empresa_id: reg.empresa_id ? String(reg.empresa_id) : "",
            empresa_nombre_raw: reg.empresa_nombre_raw || empNombre || "",
            estudiantes_reales: reg.estudiantes_reales ?? 0,
            padres_reales: reg.padres_reales ?? 0,
            staff_reales: reg.staff_reales ?? 0,
            total_real: reg.total_real != null ? String(reg.total_real) : "",
            firmado_por: reg.firmado_por || "",
            observaciones: reg.observaciones || "",
        });
        setModalOpen(true);
    };

    const guardarRegistro = async (e) => {
        e.preventDefault();
        if (!form.fecha_evento_id) return alert("Falta seleccionar la fecha/boliche.");
        setSaving(true);
        try {
            const est = Number(form.estudiantes_reales) || 0;
            const pdr = Number(form.padres_reales) || 0;
            const stf = Number(form.staff_reales) || 0;
            const totExp = form.total_real !== "" ? Number(form.total_real) : null;

            if (editRegistroId) {
                await api.put(`/asistencias-reales/${editRegistroId}`, {
                    empresa_id: form.empresa_id ? Number(form.empresa_id) : null,
                    empresa_nombre_raw: form.empresa_nombre_raw || null,
                    estudiantes_reales: est,
                    padres_reales: pdr,
                    staff_reales: stf,
                    total_real: totExp,
                    firmado_por: form.firmado_por || null,
                    observaciones: form.observaciones || null,
                });
            } else {
                await api.post("/asistencias-reales/", {
                    fecha_evento_id: Number(form.fecha_evento_id),
                    empresa_id: form.empresa_id ? Number(form.empresa_id) : null,
                    empresa_nombre_raw: form.empresa_nombre_raw || null,
                    estudiantes_reales: est,
                    padres_reales: pdr,
                    staff_reales: stf,
                    total_real: totExp,
                    firmado_por: form.firmado_por || null,
                    observaciones: form.observaciones || null,
                    origen: "MANUAL",
                });
            }
            setModalOpen(false);
            cargarNoches();
            if (selectedFeId) cargarDetalleNoche(selectedFeId);
            if (empresaIdSel) cargarCompEmpresa(empresaIdSel);
        } catch (err) {
            alert(err.response?.data?.detail || "Error al guardar registro");
        } finally {
            setSaving(false);
        }
    };

    const eliminarRegistro = async (regId) => {
        if (!window.confirm("¿Eliminar este registro de asistencia real?")) return;
        try {
            await api.delete(`/asistencias-reales/${regId}`);
            cargarNoches();
            if (selectedFeId) cargarDetalleNoche(selectedFeId);
            if (empresaIdSel) cargarCompEmpresa(empresaIdSel);
        } catch (err) {
            alert("No se pudo eliminar el registro");
        }
    };

    return (
        <div style={{ padding: "28px 32px", background: "#f1f5f9", minHeight: "100%", overflowY: "auto" }}>
            <div style={{ maxWidth: 1280, margin: "0 auto" }}>
                {/* Header */}
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: 16, marginBottom: 20 }}>
                    <div>
                        <h1 style={{ margin: "0 0 6px", color: "#0f172a", fontSize: "1.65rem", fontWeight: 800 }}>
                            🌙 Planillas Nocturnas: Reserva vs Asistencia Real
                        </h1>
                        <p style={{ margin: 0, color: "#475569", fontSize: "0.9rem" }}>
                            Cruzá lo reservado por cada empresa contra la planilla firmada de cada noche (cargada vía Claude desde foto o manual).
                        </p>
                    </div>
                    <div style={{ display: "flex", gap: 8 }}>
                        <button
                            onClick={() => setTab("noches")}
                            style={{
                                padding: "9px 18px", borderRadius: 10, border: "none", cursor: "pointer", fontWeight: 700,
                                background: tab === "noches" ? "#0f172a" : "white",
                                color: tab === "noches" ? "white" : "#334155",
                                boxShadow: "0 1px 3px rgba(0,0,0,0.08)",
                            }}
                        >
                            🌙 Por Noche / Boliche
                        </button>
                        <button
                            onClick={() => setTab("empresa")}
                            style={{
                                padding: "9px 18px", borderRadius: 10, border: "none", cursor: "pointer", fontWeight: 700,
                                background: tab === "empresa" ? "#0f172a" : "white",
                                color: tab === "empresa" ? "white" : "#334155",
                                boxShadow: "0 1px 3px rgba(0,0,0,0.08)",
                            }}
                        >
                            🏢 Por Empresa (Liquidación)
                        </button>
                    </div>
                </div>

                {/* Banner informativo sobre Claude MCP */}
                <div style={{
                    background: "linear-gradient(135deg, #eef2ff 0%, #f5f3ff 100%)",
                    border: "1px solid #c7d2fe",
                    borderRadius: 12,
                    padding: "12px 16px",
                    marginBottom: 20,
                    display: "flex",
                    alignItems: "center",
                    gap: 12,
                    fontSize: "0.86rem",
                    color: "#312e81",
                }}>
                    <span style={{ fontSize: "1.4rem" }}>🤖</span>
                    <div>
                        <strong>Carga automática con foto en Claude:</strong> Subí la foto de la planilla firmada en tu chat con Claude conectado al sistema y decile por ejemplo: <em>"Cargá esta planilla de anoche en Green Valley"</em>. Claude leerá los números y los guardará en el boliche y día correspondiente.
                    </div>
                </div>

                {tab === "noches" && (
                    <div style={{ display: "grid", gap: 20 }}>
                        {/* Filtros */}
                        <div style={cardStyle}>
                            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 12, alignItems: "end" }}>
                                <label style={labelColStyle}>
                                    <span>Desde</span>
                                    <input type="date" value={filtros.desde} onChange={(e) => setFiltros({ ...filtros, desde: e.target.value })} style={inputStyle} />
                                </label>
                                <label style={labelColStyle}>
                                    <span>Hasta</span>
                                    <input type="date" value={filtros.hasta} onChange={(e) => setFiltros({ ...filtros, hasta: e.target.value })} style={inputStyle} />
                                </label>
                                <label style={labelColStyle}>
                                    <span>Tipo de Evento</span>
                                    <select value={filtros.tipo} onChange={(e) => setFiltros({ ...filtros, tipo: e.target.value })} style={inputStyle}>
                                        <option value="DISCO">Boliches (DISCO)</option>
                                        <option value="TODOS">Todos los eventos</option>
                                    </select>
                                </label>
                                <label style={labelColStyle}>
                                    <span>Boliche / Evento</span>
                                    <select value={filtros.eventoId} onChange={(e) => setFiltros({ ...filtros, eventoId: e.target.value })} style={inputStyle}>
                                        <option value="">Todos</option>
                                        {eventos.filter(ev => filtros.tipo === "TODOS" || ev.tipo === filtros.tipo).map((ev) => (
                                            <option key={ev.id} value={ev.id}>{ev.nombre} ({ev.tipo})</option>
                                        ))}
                                    </select>
                                </label>
                                <button onClick={cargarNoches} style={btnPrimary}>Actualizar</button>
                            </div>
                        </div>

                        {/* Detalle de la noche seleccionada */}
                        {selectedFeId && (
                            <div style={cardStyle}>
                                {loadingDetalle || !detalleNoche ? (
                                    <p style={{ color: "#64748b", margin: 0 }}>Cargando comparativa de la noche...</p>
                                ) : (
                                    <>
                                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 16 }}>
                                            <div>
                                                <span style={{ fontSize: "0.75rem", fontWeight: 700, textTransform: "uppercase", color: "#6366f1" }}>
                                                    {detalleNoche.evento_tipo} · {formatDateLabel(detalleNoche.fecha)} ({detalleNoche.fecha})
                                                </span>
                                                <h2 style={{ margin: "4px 0 0", color: "#0f172a" }}>
                                                    {detalleNoche.evento_nombre}
                                                    {detalleNoche.tematica && <span style={{ fontSize: "0.95rem", color: "#64748b", fontWeight: 500 }}> — {detalleNoche.tematica}</span>}
                                                </h2>
                                            </div>
                                            <div style={{ display: "flex", gap: 8 }}>
                                                <button onClick={() => abrirModalNuevo(detalleNoche.fecha_evento_id)} style={btnPrimary}>
                                                    + Cargar empresa manual
                                                </button>
                                                <button onClick={() => { setSelectedFeId(null); setDetalleNoche(null); }} style={btnSecondary}>
                                                    Cerrar detalle
                                                </button>
                                            </div>
                                        </div>

                                        {/* Totales de la noche */}
                                        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12, marginBottom: 18 }}>
                                            <KpiCard
                                                label="Reservado Total"
                                                value={detalleNoche.totales.reservado.total}
                                                sub={`${detalleNoche.totales.reservado.estudiantes} PAX · ${detalleNoche.totales.reservado.padres} Pdr · ${detalleNoche.totales.reservado.staff} Staff`}
                                                color="#1e40af"
                                                bg="#eff6ff"
                                            />
                                            <KpiCard
                                                label="Planilla Real Total"
                                                value={detalleNoche.planilla_cargada ? detalleNoche.totales.real.total : "—"}
                                                sub={detalleNoche.planilla_cargada
                                                    ? `${detalleNoche.totales.real.estudiantes} PAX · ${detalleNoche.totales.real.padres} Pdr · ${detalleNoche.totales.real.staff} Staff`
                                                    : "Aún sin planilla cargada"}
                                                color="#047857"
                                                bg="#ecfdf5"
                                            />
                                            <KpiCard
                                                label="Diferencia Neta"
                                                value={detalleNoche.totales.diferencia.total !== null
                                                    ? (detalleNoche.totales.diferencia.total > 0 ? `+${detalleNoche.totales.diferencia.total}` : detalleNoche.totales.diferencia.total)
                                                    : "Pendiente"}
                                                sub="Real menos Reservado"
                                                color="#0f172a"
                                                bg="#f8fafc"
                                            />
                                        </div>

                                        <div style={{ overflowX: "auto" }}>
                                            <table style={tableStyle}>
                                                <thead>
                                                    <tr style={{ background: "#f8fafc" }}>
                                                        <th style={thStyle}>Empresa</th>
                                                        <th style={thStyle}>Grupos Reservados</th>
                                                        <th style={thStyle}>Reservado (Ch / P / St / Tot)</th>
                                                        <th style={thStyle}>Planilla Real (Ch / P / St / Tot)</th>
                                                        <th style={thStyle}>Dif.</th>
                                                        <th style={thStyle}>Firmado / Observaciones</th>
                                                        <th style={thStyle}>Acciones</th>
                                                    </tr>
                                                </thead>
                                                <tbody>
                                                    {detalleNoche.empresas.map((emp) => {
                                                        const reg0 = emp.real.registros?.[0] || null;
                                                        return (
                                                            <tr key={emp.key} style={{ borderBottom: "1px solid #f1f5f9" }}>
                                                                <td style={tdStyle}>
                                                                    <strong>{emp.empresa_nombre}</strong>
                                                                    {emp.empresa_id && (
                                                                        <div>
                                                                            <button
                                                                                onClick={() => navigate(`/finanzas/${emp.empresa_id}`)}
                                                                                style={{ background: "none", border: "none", color: "#2563eb", padding: 0, fontSize: "0.75rem", cursor: "pointer", fontWeight: 600 }}
                                                                            >
                                                                                Ver finanzas →
                                                                            </button>
                                                                        </div>
                                                                    )}
                                                                </td>
                                                                <td style={tdStyle}>
                                                                    {emp.reservado.grupos.length === 0 ? (
                                                                        <span style={{ color: "#94a3b8", fontSize: "0.8rem" }}>Sin reserva previa</span>
                                                                    ) : (
                                                                        emp.reservado.grupos.map((g, idx) => (
                                                                            <div key={idx} style={{ fontSize: "0.78rem", color: "#475569" }}>
                                                                                {g.grupo_nombre} ({g.total}){g.es_opcional ? " [Opc]" : ""}
                                                                            </div>
                                                                        ))
                                                                    )}
                                                                </td>
                                                                <td style={tdStyle}>
                                                                    <div style={{ fontWeight: 700, color: "#1e40af" }}>{emp.reservado.total}</div>
                                                                    <div style={{ fontSize: "0.75rem", color: "#64748b" }}>
                                                                        {emp.reservado.estudiantes} PAX · {emp.reservado.padres} P · {emp.reservado.staff} St
                                                                    </div>
                                                                </td>
                                                                <td style={tdStyle}>
                                                                    {emp.real.cargado ? (
                                                                        <>
                                                                            <div style={{ fontWeight: 800, color: "#047857" }}>{emp.real.total}</div>
                                                                            <div style={{ fontSize: "0.75rem", color: "#475569" }}>
                                                                                {emp.real.estudiantes} PAX · {emp.real.padres} P · {emp.real.staff} St
                                                                            </div>
                                                                        </>
                                                                    ) : (
                                                                        <span style={{ color: "#94a3b8", fontSize: "0.8rem" }}>—</span>
                                                                    )}
                                                                </td>
                                                                <td style={tdStyle}><DiffBadge value={emp.diferencia.total} /></td>
                                                                <td style={tdStyle}>
                                                                    {emp.real.registros.map((r) => (
                                                                        <div key={r.id} style={{ fontSize: "0.78rem", marginBottom: 4 }}>
                                                                            <span style={{
                                                                                background: r.origen === "CLAUDE_MCP" ? "#ede9fe" : "#e0f2fe",
                                                                                color: r.origen === "CLAUDE_MCP" ? "#6d28d9" : "#0369a1",
                                                                                padding: "1px 6px", borderRadius: 4, fontSize: "0.7rem", fontWeight: 700, marginRight: 5
                                                                            }}>
                                                                                {r.origen === "CLAUDE_MCP" ? "🤖 Claude" : "✏️ Manual"}
                                                                            </span>
                                                                            {r.firmado_por && <span>✍️ {r.firmado_por} </span>}
                                                                            {r.observaciones && <span style={{ color: "#475569" }}>· {r.observaciones}</span>}
                                                                        </div>
                                                                    ))}
                                                                </td>
                                                                <td style={tdStyle}>
                                                                    {reg0 ? (
                                                                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                                                                            <button onClick={() => abrirModalEditar(detalleNoche.fecha_evento_id, reg0, emp.empresa_nombre)} style={btnSmall}>
                                                                                Editar
                                                                            </button>
                                                                            <button onClick={() => eliminarRegistro(reg0.id)} style={{ ...btnSmall, background: "#fee2e2", color: "#dc2626" }}>
                                                                                Borrar
                                                                            </button>
                                                                        </div>
                                                                    ) : (
                                                                        <button onClick={() => abrirModalNuevo(detalleNoche.fecha_evento_id, emp)} style={{ ...btnSmall, background: "#dbeafe", color: "#1d4ed8" }}>
                                                                            + Cargar real
                                                                        </button>
                                                                    )}
                                                                </td>
                                                            </tr>
                                                        );
                                                    })}
                                                </tbody>
                                            </table>
                                        </div>
                                    </>
                                )}
                            </div>
                        )}

                        {/* Listado de noches */}
                        <div style={cardStyle}>
                            <h3 style={{ marginTop: 0, marginBottom: 14, color: "#0f172a" }}>Noches registradas ({noches.length})</h3>
                            {loadingNoches ? (
                                <p style={{ color: "#64748b" }}>Cargando noches...</p>
                            ) : noches.length === 0 ? (
                                <p style={{ color: "#64748b" }}>No hay noches con reservas o planillas en este filtro.</p>
                            ) : (
                                <div style={{ overflowX: "auto" }}>
                                    <table style={tableStyle}>
                                        <thead>
                                            <tr style={{ background: "#f8fafc" }}>
                                                <th style={thStyle}>Fecha</th>
                                                <th style={thStyle}>Boliche / Evento</th>
                                                <th style={thStyle}>Estado Planilla</th>
                                                <th style={thStyle}>Reservado</th>
                                                <th style={thStyle}>Real Planilla</th>
                                                <th style={thStyle}>Diferencia</th>
                                                <th style={thStyle}>Firmado por</th>
                                                <th style={thStyle}>Acción</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            {noches.map((n) => (
                                                <tr
                                                    key={n.fecha_evento_id}
                                                    style={{
                                                        borderBottom: "1px solid #f1f5f9",
                                                        background: selectedFeId === n.fecha_evento_id ? "#eff6ff" : "white",
                                                    }}
                                                >
                                                    <td style={tdStyle}>
                                                        <strong>{formatDateLabel(n.fecha)}</strong>
                                                        <div style={{ fontSize: "0.75rem", color: "#64748b" }}>{n.fecha}</div>
                                                    </td>
                                                    <td style={tdStyle}>
                                                        <strong>{n.evento_nombre}</strong>
                                                        {n.tematica && <div style={{ fontSize: "0.75rem", color: "#64748b" }}>{n.tematica}</div>}
                                                    </td>
                                                    <td style={tdStyle}>
                                                        {n.planilla_cargada ? (
                                                            <span style={{ background: "#dcfce7", color: "#15803d", padding: "3px 10px", borderRadius: 999, fontSize: "0.75rem", fontWeight: 700 }}>
                                                                ✔ Cargada ({n.registros_cargados})
                                                            </span>
                                                        ) : (
                                                            <span style={{ background: "#fef3c7", color: "#b45309", padding: "3px 10px", borderRadius: 999, fontSize: "0.75rem", fontWeight: 700 }}>
                                                                ⏳ Pendiente
                                                            </span>
                                                        )}
                                                    </td>
                                                    <td style={tdStyle}>
                                                        <strong>{n.reservado.total}</strong>
                                                        <div style={{ fontSize: "0.75rem", color: "#64748b" }}>
                                                            {n.reservado.estudiantes} PAX · {n.reservado.padres} P · {n.reservado.staff} St
                                                        </div>
                                                    </td>
                                                    <td style={tdStyle}>
                                                        {n.planilla_cargada ? (
                                                            <>
                                                                <strong style={{ color: "#047857" }}>{n.real.total}</strong>
                                                                <div style={{ fontSize: "0.75rem", color: "#475569" }}>
                                                                    {n.real.estudiantes} PAX · {n.real.padres} P · {n.real.staff} St
                                                                </div>
                                                            </>
                                                        ) : "—"}
                                                    </td>
                                                    <td style={tdStyle}><DiffBadge value={n.diferencia} /></td>
                                                    <td style={tdStyle}>{n.firmado_por || "—"}</td>
                                                    <td style={tdStyle}>
                                                        <button
                                                            onClick={() => setSelectedFeId(n.fecha_evento_id)}
                                                            style={btnPrimarySmall}
                                                        >
                                                            Ver / Cargar
                                                        </button>
                                                    </td>
                                                </tr>
                                            ))}
                                        </tbody>
                                    </table>
                                </div>
                            )}
                        </div>
                    </div>
                )}

                {tab === "empresa" && (
                    <div style={{ display: "grid", gap: 20 }}>
                        <div style={cardStyle}>
                            <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
                                <label style={{ ...labelColStyle, flex: "1 1 260px" }}>
                                    <span>Seleccionar Empresa</span>
                                    <select value={empresaIdSel} onChange={(e) => setEmpresaIdSel(e.target.value)} style={inputStyle}>
                                        <option value="">-- Elegí una empresa --</option>
                                        {empresas.map((e) => (
                                            <option key={e.id} value={e.id}>{e.nombre}</option>
                                        ))}
                                    </select>
                                </label>
                                <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: "0.85rem", fontWeight: 600, color: "#334155", paddingBottom: 8 }}>
                                    <input type="checkbox" checked={soloDiscos} onChange={(e) => setSoloDiscos(e.target.checked)} />
                                    Solo Boliches (DISCO)
                                </label>
                                {empresaIdSel && (
                                    <>
                                        <button
                                            onClick={() => window.open(`${BASE_URL}/asistencias-reales/empresa/${empresaIdSel}/excel?solo_discos=${soloDiscos}`, "_blank")}
                                            style={{ ...btnSecondary, background: "#16a34a", color: "white", border: "none" }}
                                        >
                                            📊 Exportar Excel
                                        </button>
                                        <button
                                            onClick={() => navigate(`/finanzas/${empresaIdSel}`)}
                                            style={btnPrimary}
                                        >
                                            💰 Ir a Liquidación (Finanzas)
                                        </button>
                                    </>
                                )}
                            </div>
                        </div>

                        {loadingEmp && <div style={cardStyle}><p style={{ margin: 0, color: "#64748b" }}>Cargando comparativa...</p></div>}

                        {!loadingEmp && compEmpresa && (
                            <div style={cardStyle}>
                                <h2 style={{ marginTop: 0, marginBottom: 14, color: "#0f172a" }}>
                                    {compEmpresa.empresa_nombre} — Comparativa para Liquidación
                                </h2>

                                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12, marginBottom: 18 }}>
                                    <KpiCard
                                        label="Noches con planilla"
                                        value={`${compEmpresa.resumen.noches_con_planilla} / ${compEmpresa.resumen.total_noches}`}
                                        sub="Noches cargadas"
                                        color="#334155"
                                        bg="#f8fafc"
                                    />
                                    <KpiCard
                                        label="Reservado (Noches cargadas)"
                                        value={compEmpresa.resumen.reservado_noches_con_planilla}
                                        sub={`Total reservado global: ${compEmpresa.resumen.reservado_total}`}
                                        color="#1e40af"
                                        bg="#eff6ff"
                                    />
                                    <KpiCard
                                        label="Real Planilla Firmada"
                                        value={compEmpresa.resumen.real_total}
                                        sub={`${compEmpresa.resumen.real_estudiantes} PAX · ${compEmpresa.resumen.real_padres} P · ${compEmpresa.resumen.real_staff} St`}
                                        color="#047857"
                                        bg="#ecfdf5"
                                    />
                                    <KpiCard
                                        label="Diferencia (Real - Res)"
                                        value={compEmpresa.resumen.diferencia_noches_cargadas > 0
                                            ? `+${compEmpresa.resumen.diferencia_noches_cargadas}`
                                            : compEmpresa.resumen.diferencia_noches_cargadas}
                                        sub="Sobre noches con planilla"
                                        color="#0f172a"
                                        bg="#fefce8"
                                    />
                                </div>

                                <div style={{ overflowX: "auto" }}>
                                    <table style={tableStyle}>
                                        <thead>
                                            <tr style={{ background: "#f8fafc" }}>
                                                <th style={thStyle}>Fecha</th>
                                                <th style={thStyle}>Boliche / Evento</th>
                                                <th style={thStyle}>Grupos</th>
                                                <th style={thStyle}>Reservado</th>
                                                <th style={thStyle}>Real Planilla</th>
                                                <th style={thStyle}>Diferencia</th>
                                                <th style={thStyle}>Firmado / Obs</th>
                                                <th style={thStyle}>Acción</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            {compEmpresa.noches.map((n) => {
                                                const reg0 = n.real.registros?.[0] || null;
                                                return (
                                                    <tr key={n.fecha_evento_id} style={{ borderBottom: "1px solid #f1f5f9" }}>
                                                        <td style={tdStyle}>
                                                            <strong>{formatDateLabel(n.fecha)}</strong>
                                                            <div style={{ fontSize: "0.75rem", color: "#64748b" }}>{n.fecha}</div>
                                                        </td>
                                                        <td style={tdStyle}>
                                                            <strong>{n.evento_nombre}</strong>
                                                            {n.tematica && <div style={{ fontSize: "0.75rem", color: "#64748b" }}>{n.tematica}</div>}
                                                        </td>
                                                        <td style={tdStyle}>
                                                            {n.reservado.grupos.map((g, i) => (
                                                                <div key={i} style={{ fontSize: "0.78rem", color: "#475569" }}>
                                                                    {g.grupo_nombre} ({g.total})
                                                                </div>
                                                            ))}
                                                        </td>
                                                        <td style={tdStyle}>
                                                            <strong style={{ color: "#1e40af" }}>{n.reservado.total}</strong>
                                                            <div style={{ fontSize: "0.75rem", color: "#64748b" }}>
                                                                {n.reservado.estudiantes} PAX · {n.reservado.padres} P · {n.reservado.staff} St
                                                            </div>
                                                        </td>
                                                        <td style={tdStyle}>
                                                            {n.real.cargado ? (
                                                                <>
                                                                    <strong style={{ color: "#047857" }}>{n.real.total}</strong>
                                                                    <div style={{ fontSize: "0.75rem", color: "#475569" }}>
                                                                        {n.real.estudiantes} PAX · {n.real.padres} P · {n.real.staff} St
                                                                    </div>
                                                                </>
                                                            ) : "—"}
                                                        </td>
                                                        <td style={tdStyle}><DiffBadge value={n.diferencia?.total} /></td>
                                                        <td style={tdStyle}>
                                                            <div style={{ fontSize: "0.78rem" }}>{n.real.firmado_por || ""}</div>
                                                            <div style={{ fontSize: "0.75rem", color: "#64748b" }}>{n.real.observaciones || ""}</div>
                                                        </td>
                                                        <td style={tdStyle}>
                                                            {reg0 ? (
                                                                <button
                                                                    onClick={() => abrirModalEditar(n.fecha_evento_id, reg0, compEmpresa.empresa_nombre)}
                                                                    style={btnSmall}
                                                                >
                                                                    Editar
                                                                </button>
                                                            ) : (
                                                                <button
                                                                    onClick={() => abrirModalNuevo(n.fecha_evento_id, { empresa_id: compEmpresa.empresa_id, empresa_nombre: compEmpresa.empresa_nombre })}
                                                                    style={{ ...btnSmall, background: "#dbeafe", color: "#1d4ed8" }}
                                                                >
                                                                    + Cargar
                                                                </button>
                                                            )}
                                                        </td>
                                                    </tr>
                                                );
                                            })}
                                        </tbody>
                                    </table>
                                </div>
                            </div>
                        )}
                    </div>
                )}

                {/* Modal de carga / edición manual */}
                {modalOpen && (
                    <div style={{ position: "fixed", inset: 0, background: "rgba(15,23,42,0.6)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1200, padding: 16 }}>
                        <div style={{ background: "white", borderRadius: 16, padding: 24, width: "100%", maxWidth: 480, boxShadow: "0 20px 50px rgba(0,0,0,0.25)" }}>
                            <h3 style={{ marginTop: 0, marginBottom: 16 }}>
                                {editRegistroId ? "✏️ Editar Asistencia Real" : "➕ Cargar Asistencia Real"}
                            </h3>
                            <form onSubmit={guardarRegistro} style={{ display: "grid", gap: 12 }}>
                                <label style={labelColStyle}>
                                    <span>Empresa</span>
                                    <select
                                        value={form.empresa_id}
                                        onChange={(e) => {
                                            const emp = empresas.find((x) => String(x.id) === e.target.value);
                                            setForm({ ...form, empresa_id: e.target.value, empresa_nombre_raw: emp ? emp.nombre : form.empresa_nombre_raw });
                                        }}
                                        style={inputStyle}
                                    >
                                        <option value="">(Sin vincular / Otro)</option>
                                        {empresas.map((e) => (
                                            <option key={e.id} value={e.id}>{e.nombre}</option>
                                        ))}
                                    </select>
                                </label>
                                {!form.empresa_id && (
                                    <label style={labelColStyle}>
                                        <span>Nombre en planilla</span>
                                        <input value={form.empresa_nombre_raw} onChange={(e) => setForm({ ...form, empresa_nombre_raw: e.target.value })} style={inputStyle} placeholder="Nombre leído" />
                                    </label>
                                )}
                                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 10 }}>
                                    <label style={labelColStyle}>
                                        <span>Chicos (PAX)</span>
                                        <input type="number" min="0" value={form.estudiantes_reales} onChange={(e) => setForm({ ...form, estudiantes_reales: e.target.value })} style={inputStyle} />
                                    </label>
                                    <label style={labelColStyle}>
                                        <span>Padres</span>
                                        <input type="number" min="0" value={form.padres_reales} onChange={(e) => setForm({ ...form, padres_reales: e.target.value })} style={inputStyle} />
                                    </label>
                                    <label style={labelColStyle}>
                                        <span>Staff</span>
                                        <input type="number" min="0" value={form.staff_reales} onChange={(e) => setForm({ ...form, staff_reales: e.target.value })} style={inputStyle} />
                                    </label>
                                </div>
                                <label style={labelColStyle}>
                                    <span>Total Real (opcional si se calcula automático)</span>
                                    <input
                                        type="number"
                                        min="0"
                                        placeholder={`Automático: ${(Number(form.estudiantes_reales) || 0) + (Number(form.padres_reales) || 0) + (Number(form.staff_reales) || 0)}`}
                                        value={form.total_real}
                                        onChange={(e) => setForm({ ...form, total_real: e.target.value })}
                                        style={inputStyle}
                                    />
                                </label>
                                <label style={labelColStyle}>
                                    <span>Firmado por (Generales)</span>
                                    <input value={form.firmado_por} onChange={(e) => setForm({ ...form, firmado_por: e.target.value })} style={inputStyle} placeholder="Ej: Juan / Marcos" />
                                </label>
                                <label style={labelColStyle}>
                                    <span>Observaciones</span>
                                    <input value={form.observaciones} onChange={(e) => setForm({ ...form, observaciones: e.target.value })} style={inputStyle} placeholder="Notas de la planilla" />
                                </label>
                                <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 6 }}>
                                    <button type="button" onClick={() => setModalOpen(false)} style={btnSecondary}>Cancelar</button>
                                    <button type="submit" disabled={saving} style={btnPrimary}>{saving ? "Guardando..." : "Guardar"}</button>
                                </div>
                            </form>
                        </div>
                    </div>
                )}
            </div>
        </div>
    );
}

function KpiCard({ label, value, sub, color, bg }) {
    return (
        <div style={{ background: bg, padding: "14px 16px", borderRadius: 12, border: "1px solid #e2e8f0" }}>
            <div style={{ fontSize: "0.72rem", fontWeight: 700, textTransform: "uppercase", color: "#64748b" }}>{label}</div>
            <div style={{ fontSize: "1.55rem", fontWeight: 800, color, margin: "4px 0" }}>{value}</div>
            <div style={{ fontSize: "0.75rem", color: "#64748b" }}>{sub}</div>
        </div>
    );
}

const cardStyle = {
    background: "white",
    borderRadius: 14,
    padding: 20,
    boxShadow: "0 2px 8px rgba(15,23,42,0.06)",
    border: "1px solid #e2e8f0",
};

const labelColStyle = {
    display: "flex",
    flexDirection: "column",
    gap: 5,
    fontSize: "0.8rem",
    fontWeight: 600,
    color: "#475569",
};

const inputStyle = {
    padding: "8px 10px",
    borderRadius: 8,
    border: "1px solid #cbd5e1",
    fontSize: "0.88rem",
    background: "white",
};

const btnPrimary = {
    padding: "9px 16px",
    borderRadius: 8,
    border: "none",
    background: "#2563eb",
    color: "white",
    fontWeight: 700,
    cursor: "pointer",
    fontSize: "0.85rem",
};

const btnPrimarySmall = {
    padding: "5px 10px",
    borderRadius: 6,
    border: "none",
    background: "#2563eb",
    color: "white",
    fontWeight: 600,
    cursor: "pointer",
    fontSize: "0.78rem",
};

const btnSecondary = {
    padding: "9px 16px",
    borderRadius: 8,
    border: "1px solid #cbd5e1",
    background: "white",
    color: "#334155",
    fontWeight: 600,
    cursor: "pointer",
    fontSize: "0.85rem",
};

const btnSmall = {
    padding: "4px 9px",
    borderRadius: 6,
    border: "none",
    background: "#f1f5f9",
    color: "#334155",
    fontWeight: 600,
    cursor: "pointer",
    fontSize: "0.75rem",
};

const tableStyle = {
    width: "100%",
    borderCollapse: "collapse",
    textAlign: "left",
    fontSize: "0.85rem",
};

const thStyle = {
    padding: "10px 12px",
    fontSize: "0.72rem",
    textTransform: "uppercase",
    letterSpacing: "0.04em",
    color: "#475569",
    borderBottom: "2px solid #e2e8f0",
};

const tdStyle = {
    padding: "10px 12px",
    verticalAlign: "top",
};
