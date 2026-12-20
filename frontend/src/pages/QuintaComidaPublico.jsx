import { useState, useEffect, useCallback, useMemo } from "react";
import { useParams } from "react-router-dom";
import api from "../api";
import "./quintaComida.css";

function parseISODate(iso) {
  if (!iso) return null;
  const [y, m, d] = String(iso).split("-").map(Number);
  if (!y || !m || !d) return null;
  return new Date(y, m - 1, d);
}

function addDaysISO(iso, days) {
  const dt = parseISODate(iso) || new Date();
  dt.setDate(dt.getDate() + days);
  const y = dt.getFullYear();
  const m = String(dt.getMonth() + 1).padStart(2, "0");
  const d = String(dt.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function formatFechaLarga(iso) {
  const dt = parseISODate(iso);
  if (!dt) return iso || "—";
  return dt.toLocaleDateString("es-AR", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
}

function formatFechaCorta(iso) {
  const dt = parseISODate(iso);
  if (!dt) return "—";
  return dt.toLocaleDateString("es-AR", {
    day: "2-digit",
    month: "2-digit",
  });
}

function formatDowCorto(iso) {
  const dt = parseISODate(iso);
  if (!dt) return "";
  return dt.toLocaleDateString("es-AR", { weekday: "short" }).replace(".", "");
}

function formatHoraActualizado(iso) {
  if (!iso) return "";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "";
  return dt.toLocaleTimeString("es-AR", { hour: "2-digit", minute: "2-digit" });
}

function formatDesglosePax(est, pad, staff) {
  const parts = [];
  parts.push(`${est} ${est === 1 ? "chico" : "chicos"}`);
  parts.push(`${pad} ${pad === 1 ? "padre" : "padres"}`);
  parts.push(`${staff} staff`);
  return parts.join(" · ");
}

function limpiarTelefono(raw) {
  if (!raw) return "";
  return String(raw).replace(/[^\d+]/g, "");
}

function linkWhatsApp(raw) {
  const digits = String(raw || "").replace(/\D/g, "");
  if (digits.length < 7) return null;
  return `https://wa.me/${digits}`;
}

function formatRestriccionCorta(celiacos, restricciones) {
  const parts = [];
  if (celiacos > 0) {
    parts.push(`${celiacos} ${celiacos === 1 ? "celíaco" : "celíacos"}`);
  }
  if (restricciones) {
    parts.push(restricciones);
  }
  return parts.join(" · ");
}

function construirTextoWhatsApp(data, empresasFiltradas) {
  const fechaLabel = formatFechaLarga(data.fecha_seleccionada);
  const lineas = [
    `🍽️ *QUINTA COMIDA — ${fechaLabel.toUpperCase()}*`,
    `Total: *${data.resumen_dia.total_pax} PAX* (${formatDesglosePax(
      data.resumen_dia.total_estudiantes,
      data.resumen_dia.total_padres,
      data.resumen_dia.total_staff
    )})`,
  ];
  if (data.resumen_dia.total_celiacos > 0) {
    lineas.push(`⚠️ *Comidas especiales:* ${data.resumen_dia.total_celiacos} celíaco(s)`);
  }
  lineas.push("");

  empresasFiltradas.forEach((emp) => {
    lineas.push(
      `🏢 *${emp.empresa_nombre}* — ${emp.totales.pax} PAX (${formatDesglosePax(
        emp.totales.estudiantes,
        emp.totales.padres,
        emp.totales.staff
      )})`
    );
    emp.grupos.forEach((g) => {
      if (emp.grupos.length > 1) {
        lineas.push(
          `   • Grupo: ${g.nombre} (${g.total_pax} PAX: ${g.estudiantes} ch / ${g.padres} p / ${g.staff} staff)`
        );
      }
      if (g.tiene_restriccion) {
        lineas.push(`   ⚠️ Comida especial: ${formatRestriccionCorta(g.cantidad_celiacos, g.restricciones_alimentarias)}`);
      }
      if (g.discos_hoy.length > 0) {
        const dTxt = g.discos_hoy
          .map((d) => `${d.nombre}${d.horario ? ` (${d.horario})` : ""}`)
          .join(", ");
        lineas.push(`   🎉 Hoy: ${dTxt}`);
      } else {
        lineas.push("   🎉 Hoy: Sin discoteca asignada");
      }
      if (g.hoteles.length > 0) {
        const hTxt = g.hoteles.map((h) => h.hotel_nombre).join(", ");
        lineas.push(`   🏨 Hotel: ${hTxt}`);
      }
      if (g.contacto) {
        lineas.push(`   📞 Contacto: ${g.contacto}`);
      }
      if (g.notas_quinta_comida) {
        lineas.push(`   📝 Nota: ${g.notas_quinta_comida}`);
      }
    });
    lineas.push("");
  });

  return lineas.join("\n").trim();
}

export default function QuintaComidaPublico() {
  const { token } = useParams();
  const [tab, setTab] = useState("dia"); // "dia" | "empresas"
  const [fecha, setFecha] = useState("");
  const [incluirPasadas, setIncluirPasadas] = useState(false);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [errorStatus, setErrorStatus] = useState(null);

  // Filtros
  const [busqueda, setBusqueda] = useState("");
  const [soloDietas, setSoloDietas] = useState(false);
  const [filtroDisco, setFiltroDisco] = useState("");
  const [copiado, setCopiado] = useState(false);

  const cargar = useCallback(
    async (fechaParam, pasadasParam) => {
      setLoading(true);
      setError("");
      setErrorStatus(null);
      try {
        const params = {
          incluir_pasadas: pasadasParam,
          dias_atras: 2,
          dias_adelante: 14,
        };
        if (fechaParam) params.fecha = fechaParam;
        const res = await api.get(`/quinta-comida/publico/${token}`, { params });
        setData(res.data);
        if (!fechaParam && res.data?.fecha_seleccionada) {
          setFecha(res.data.fecha_seleccionada);
        }
      } catch (err) {
        setErrorStatus(err.response?.status || 500);
        setError(
          err.response?.data?.detail ||
            "No se pudo cargar la información de Quinta Comida."
        );
      } finally {
        setLoading(false);
      }
    },
    [token]
  );

  useEffect(() => {
    cargar(fecha, incluirPasadas);
  }, [cargar, fecha, incluirPasadas]);

  // Limpiar filtro de disco si ya no existe en el nuevo día
  useEffect(() => {
    if (!filtroDisco || !data?.resumen_dia?.discotecas_hoy) return;
    const existe = data.resumen_dia.discotecas_hoy.some(
      (d) => d.nombre === filtroDisco
    );
    if (!existe) setFiltroDisco("");
  }, [data, filtroDisco]);

  const empresasFiltradas = useMemo(() => {
    const lista = data?.empresas_dia || [];
    const q = busqueda.trim().toLowerCase();
    return lista
      .map((emp) => {
        const gruposMatch = emp.grupos.filter((g) => {
          if (soloDietas && !g.tiene_restriccion) return false;
          if (
            filtroDisco &&
            !g.discos_hoy.some((d) => d.nombre === filtroDisco)
          ) {
            return false;
          }
          if (!q) return true;
          const haystack = [
            emp.empresa_nombre,
            g.nombre,
            g.restricciones_alimentarias,
            g.notas_quinta_comida,
            g.contacto,
            ...g.hoteles.map((h) => h.hotel_nombre),
            ...g.discos_hoy.map((d) => d.nombre),
            ...g.otras_actividades_hoy.map((a) => a.nombre),
          ]
            .filter(Boolean)
            .join(" ")
            .toLowerCase();
          return haystack.includes(q);
        });
        if (gruposMatch.length === 0) return null;
        return { ...emp, grupos: gruposMatch };
      })
      .filter(Boolean);
  }, [data, busqueda, soloDietas, filtroDisco]);

  const proximasFiltradas = useMemo(() => {
    const lista = data?.proximas_empresas || [];
    const q = busqueda.trim().toLowerCase();
    return lista.filter((g) => {
      if (soloDietas && !g.tiene_restriccion) return false;
      if (!q) return true;
      const haystack = [
        g.empresa_nombre,
        g.nombre,
        g.restricciones_alimentarias,
        g.notas_quinta_comida,
        g.contacto,
        ...g.hoteles.map((h) => h.hotel_nombre),
        ...g.discos_programadas.map((d) => d.nombre),
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [data, busqueda, soloDietas]);

  const copiarResumen = async () => {
    if (!data || empresasFiltradas.length === 0) return;
    const texto = construirTextoWhatsApp(data, empresasFiltradas);
    try {
      await navigator.clipboard.writeText(texto);
      setCopiado(true);
      setTimeout(() => setCopiado(false), 2200);
    } catch {
      window.prompt("Copiá este resumen:", texto);
    }
  };

  const irProximoDiaActivo = () => {
    const hoy = data?.hoy;
    const proximo = (data?.agenda_dias || []).find(
      (d) => d.fecha > (data?.fecha_seleccionada || hoy) && d.total_grupos > 0
    );
    if (proximo) {
      setFecha(proximo.fecha);
      return;
    }
    const primeroFuturo = (data?.proximas_empresas || []).find(
      (g) => g.fecha_entrada && g.fecha_entrada >= (hoy || "")
    );
    if (primeroFuturo) {
      setFecha(primeroFuturo.fecha_entrada);
    }
  };

  if (loading && !data) {
    return (
      <div className="qc-page">
        <div className="qc-header">
          <div className="qc-header-inner">
            <div className="qc-brand">
              <div className="qc-brand-icon">🍽️</div>
              <div>
                <h1 className="qc-title">Quinta Comida</h1>
                <p className="qc-subtitle">Cargando agenda para proveedores...</p>
              </div>
            </div>
          </div>
        </div>
        <div className="qc-container">
          <div className="qc-empty">
            <div className="qc-empty-icon">⏳</div>
            <p className="qc-empty-title">Preparando la información del día</p>
            <p style={{ margin: 0, fontSize: "0.88rem" }}>Un segundo por favor.</p>
          </div>
        </div>
      </div>
    );
  }

  if (error && !data) {
    return (
      <div className="qc-page">
        <div className="qc-header">
          <div className="qc-header-inner">
            <div className="qc-brand">
              <div className="qc-brand-icon">🍽️</div>
              <div>
                <h1 className="qc-title">Quinta Comida</h1>
                <p className="qc-subtitle">Acceso para proveedores</p>
              </div>
            </div>
          </div>
        </div>
        <div className="qc-container">
          <div className="qc-empty">
            <div className="qc-empty-icon">
              {errorStatus === 403 ? "⏸️" : "🔒"}
            </div>
            <p className="qc-empty-title">
              {errorStatus === 403
                ? "Link pausado temporalmente"
                : "Link no válido o vencido"}
            </p>
            <p style={{ margin: 0, fontSize: "0.9rem" }}>{error}</p>
            <p style={{ margin: "10px 0 0", fontSize: "0.82rem", color: "#64748b" }}>
              Solicitá el link actualizado al equipo de coordinación.
            </p>
          </div>
        </div>
      </div>
    );
  }

  const hoyISO = data?.hoy || "";
  const mananaISO = hoyISO ? addDaysISO(hoyISO, 1) : "";
  const fechaActual = data?.fecha_seleccionada || hoyISO;
  const resumen = data?.resumen_dia || {
    total_pax: 0,
    total_estudiantes: 0,
    total_padres: 0,
    total_staff: 0,
    total_celiacos: 0,
    grupos_con_restricciones: 0,
    total_empresas: 0,
    total_grupos: 0,
    discotecas_hoy: [],
  };

  return (
    <div className="qc-page">
      {/* ── Header ── */}
      <header className="qc-header">
        <div className="qc-header-inner">
          <div className="qc-brand">
            <div className="qc-brand-icon">🍽️</div>
            <div>
              <h1 className="qc-title">{data?.link_nombre || "Quinta Comida"}</h1>
              <p className="qc-subtitle">
                Agenda operativa diaria · Empresas, PAX, comidas especiales, discoteca, hotel y contacto
              </p>
            </div>
          </div>
          <div className="qc-header-meta no-print">
            <span className="qc-updated-pill">
              <span className="qc-dot-live" />
              Actualizado {formatHoraActualizado(data?.actualizado_en)}
            </span>
            <button
              type="button"
              className="qc-btn-ghost"
              onClick={() => cargar(fechaActual, incluirPasadas)}
            >
              {loading ? "Actualizando..." : "↻ Actualizar"}
            </button>
          </div>
        </div>
      </header>

      {/* ── Tabs ── */}
      <nav className="qc-tabs-wrap no-print">
        <div className="qc-tabs">
          <button
            type="button"
            className={`qc-tab ${tab === "dia" ? "active" : ""}`}
            onClick={() => setTab("dia")}
          >
            📅 Día a día
          </button>
          <button
            type="button"
            className={`qc-tab ${tab === "empresas" ? "active" : ""}`}
            onClick={() => setTab("empresas")}
          >
            🏢 Próximas empresas ({data?.proximas_empresas?.length || 0})
          </button>
        </div>
      </nav>

      <main className="qc-container">
        {tab === "dia" ? (
          <>
            {/* ── Barra de fecha ── */}
            <div className="qc-date-bar">
              <div>
                <div className="qc-selected-label">
                  {formatFechaLarga(fechaActual)}
                  {fechaActual === hoyISO && (
                    <span
                      className="qc-badge blue"
                      style={{ marginLeft: 8, verticalAlign: "middle" }}
                    >
                      HOY
                    </span>
                  )}
                  {fechaActual === mananaISO && (
                    <span
                      className="qc-badge slate"
                      style={{ marginLeft: 8, verticalAlign: "middle" }}
                    >
                      MAÑANA
                    </span>
                  )}
                </div>
              </div>

              <div className="qc-date-nav no-print">
                <button
                  type="button"
                  className="qc-icon-btn"
                  title="Día anterior"
                  onClick={() => setFecha(addDaysISO(fechaActual, -1))}
                >
                  ‹
                </button>
                <button
                  type="button"
                  className={`qc-quick-btn ${fechaActual === hoyISO ? "active" : ""}`}
                  onClick={() => setFecha(hoyISO)}
                >
                  Hoy
                </button>
                <button
                  type="button"
                  className={`qc-quick-btn ${fechaActual === mananaISO ? "active" : ""}`}
                  onClick={() => setFecha(mananaISO)}
                >
                  Mañana
                </button>
                <button
                  type="button"
                  className="qc-icon-btn"
                  title="Día siguiente"
                  onClick={() => setFecha(addDaysISO(fechaActual, 1))}
                >
                  ›
                </button>
                <input
                  type="date"
                  className="qc-date-input"
                  value={fechaActual}
                  onChange={(e) => {
                    if (e.target.value) setFecha(e.target.value);
                  }}
                />
              </div>
            </div>

            {/* ── Tira horizontal de días ── */}
            <div className="qc-strip no-print">
              {(data?.agenda_dias || []).map((d) => {
                const isSelected = d.fecha === fechaActual;
                const dayNum = String(d.fecha).split("-")[2];
                return (
                  <button
                    key={d.fecha}
                    type="button"
                    className={`qc-day-pill ${isSelected ? "selected" : ""} ${
                      d.es_hoy ? "today" : ""
                    } ${d.total_grupos === 0 ? "empty" : ""}`}
                    onClick={() => setFecha(d.fecha)}
                  >
                    {d.tiene_restricciones && (
                      <span
                        className="qc-day-dot"
                        title="Hay comidas especiales este día"
                      />
                    )}
                    <span className="qc-day-dow">
                      {d.es_hoy ? "Hoy" : formatDowCorto(d.fecha)}
                    </span>
                    <span className="qc-day-num">{dayNum}</span>
                    <span className="qc-day-pax">
                      {d.total_grupos > 0 ? `${d.total_pax} pax` : "—"}
                    </span>
                  </button>
                );
              })}
            </div>

            {/* ── KPIs del día ── */}
            <section className="qc-kpis">
              <div className="qc-kpi">
                <div className="qc-kpi-label">Total PAX del día</div>
                <div className="qc-kpi-val">{resumen.total_pax}</div>
                <div className="qc-kpi-sub">
                  {formatDesglosePax(
                    resumen.total_estudiantes,
                    resumen.total_padres,
                    resumen.total_staff
                  )}
                </div>
              </div>
              <div className="qc-kpi">
                <div className="qc-kpi-label">Empresas / Grupos</div>
                <div className="qc-kpi-val">
                  {resumen.total_empresas}
                  <span style={{ fontSize: "1rem", fontWeight: 600, color: "#64748b", marginLeft: 6 }}>
                    ({resumen.total_grupos} {resumen.total_grupos === 1 ? "grupo" : "grupos"})
                  </span>
                </div>
                <div className="qc-kpi-sub">
                  {resumen.discotecas_hoy.length > 0
                    ? `${resumen.discotecas_hoy.length} ${
                        resumen.discotecas_hoy.length === 1 ? "discoteca activa" : "discotecas activas"
                      }`
                    : "Sin discotecas asignadas hoy"}
                </div>
              </div>
              <div className={`qc-kpi ${resumen.total_celiacos > 0 || resumen.grupos_con_restricciones > 0 ? "alert" : ""}`}>
                <div className="qc-kpi-label">Comidas especiales</div>
                <div className="qc-kpi-val">
                  {resumen.total_celiacos > 0 ? `⚠️ ${resumen.total_celiacos}` : resumen.grupos_con_restricciones > 0 ? `⚠️ ${resumen.grupos_con_restricciones}` : "0"}
                </div>
                <div className="qc-kpi-sub">
                  {resumen.grupos_con_restricciones > 0
                    ? `${resumen.grupos_con_restricciones} ${
                        resumen.grupos_con_restricciones === 1 ? "grupo con comida especial" : "grupos con comidas especiales"
                      }`
                    : "Sin comidas especiales reportadas"}
                </div>
              </div>
            </section>

            {/* ── Filtros por discoteca (si hay discos hoy) ── */}
            {resumen.discotecas_hoy.length > 0 && (
              <div className="qc-disco-filters no-print">
                <button
                  type="button"
                  className={`qc-chip ${filtroDisco === "" ? "active" : ""}`}
                  onClick={() => setFiltroDisco("")}
                >
                  🎵 Todas las discotecas
                </button>
                {resumen.discotecas_hoy.map((d) => (
                  <button
                    key={d.nombre}
                    type="button"
                    className={`qc-chip ${filtroDisco === d.nombre ? "active" : ""}`}
                    onClick={() =>
                      setFiltroDisco(filtroDisco === d.nombre ? "" : d.nombre)
                    }
                  >
                    {d.nombre} ({d.pax} pax)
                  </button>
                ))}
              </div>
            )}

            {/* ── Buscador y acciones ── */}
            <div className="qc-toolbar no-print">
              <input
                type="search"
                className="qc-search"
                placeholder="🔍 Buscar empresa, grupo, hotel o discoteca..."
                value={busqueda}
                onChange={(e) => setBusqueda(e.target.value)}
              />
              <div className="qc-actions">
                <button
                  type="button"
                  className={`qc-chip alert ${soloDietas ? "active" : ""}`}
                  onClick={() => setSoloDietas((v) => !v)}
                >
                  🌾 Solo comidas especiales
                </button>
                <button
                  type="button"
                  className="qc-btn-action wa"
                  onClick={copiarResumen}
                  disabled={empresasFiltradas.length === 0}
                >
                  {copiado ? "✓ Copiado" : "📋 Copiar resumen"}
                </button>
                <button
                  type="button"
                  className="qc-btn-action"
                  onClick={() => window.print()}
                >
                  🖨️ Imprimir
                </button>
              </div>
            </div>

            {/* ── Tarjetas de empresas del día ── */}
            {empresasFiltradas.length === 0 ? (
              <div className="qc-empty">
                <div className="qc-empty-icon">
                  {resumen.total_grupos === 0 ? "😌" : "🔍"}
                </div>
                <p className="qc-empty-title">
                  {resumen.total_grupos === 0
                    ? "No hay empresas con Quinta Comida este día"
                    : "Ninguna empresa coincide con el filtro actual"}
                </p>
                <p style={{ margin: "0 0 14px", fontSize: "0.88rem" }}>
                  {resumen.total_grupos === 0
                    ? "Podés elegir otra fecha en la barra superior o saltar al próximo día con movimiento."
                    : "Probá limpiando el buscador o los filtros."}
                </p>
                {resumen.total_grupos === 0 ? (
                  <button
                    type="button"
                    className="qc-btn-action"
                    onClick={irProximoDiaActivo}
                  >
                    Ir al próximo día con grupos →
                  </button>
                ) : (
                  <button
                    type="button"
                    className="qc-btn-action"
                    onClick={() => {
                      setBusqueda("");
                      setSoloDietas(false);
                      setFiltroDisco("");
                    }}
                  >
                    Limpiar filtros
                  </button>
                )}
              </div>
            ) : (
              <section className="qc-cards">
                {empresasFiltradas.map((emp) => {
                  const totalGrupoUnico = emp.grupos.length === 1;
                  const primerContacto = emp.numero_contacto;
                  const waEmp = linkWhatsApp(primerContacto);

                  return (
                    <article
                      key={emp.empresa_id}
                      className={`qc-card ${emp.tiene_restriccion ? "has-alert" : ""}`}
                    >
                      {/* Cabecera de empresa */}
                      <div className="qc-card-header">
                        <div>
                          <h2 className="qc-company-name">{emp.empresa_nombre}</h2>
                          <div className="qc-company-sub">
                            <span>
                              {formatDesglosePax(
                                emp.totales.estudiantes,
                                emp.totales.padres,
                                emp.totales.staff
                              )}
                            </span>
                            {emp.grupos.length > 1 && (
                              <span className="qc-badge slate">
                                {emp.grupos.length} grupos
                              </span>
                            )}
                            {emp.totales.celiacos > 0 && (
                              <span className="qc-badge red">
                                🌾 {emp.totales.celiacos}{" "}
                                {emp.totales.celiacos === 1 ? "celíaco" : "celíacos"}
                              </span>
                            )}
                          </div>
                        </div>
                        <div className="qc-pax-box">
                          {emp.totales.tiene_pagantes_especificos &&
                            emp.totales.pagantes_quinta !== emp.totales.pax && (
                              <span className="qc-badge amber">
                                5ta comida: {emp.totales.pagantes_quinta} pax
                              </span>
                            )}
                          <div className="qc-pax-total">
                            {emp.totales.pax} PAX
                          </div>
                          {waEmp && totalGrupoUnico && (
                            <a
                              href={waEmp}
                              target="_blank"
                              rel="noreferrer"
                              className="qc-contact-link wa no-print"
                            >
                              WhatsApp
                            </a>
                          )}
                        </div>
                      </div>

                      {/* Bloques por grupo */}
                      {emp.grupos.map((g) => {
                        const waGrupo = linkWhatsApp(g.contacto);
                        const telGrupo = limpiarTelefono(g.contacto);

                        return (
                          <div key={g.id} className="qc-group-block">
                            <div className="qc-group-top">
                              <div className="qc-group-title-row">
                                <span className="qc-group-name">
                                  {totalGrupoUnico ? `Grupo: ${g.nombre}` : g.nombre}
                                </span>
                                {!totalGrupoUnico && (
                                  <span className="qc-badge slate">
                                    {g.total_pax} pax ({g.estudiantes} ch · {g.padres} p · {g.staff} staff)
                                  </span>
                                )}
                                <span className="qc-badge slate">
                                  Día {g.dia_estadia}/{g.noches_totales} · Sale{" "}
                                  {formatFechaCorta(g.fecha_salida)}
                                </span>
                                {g.es_primer_dia && (
                                  <span className="qc-badge green">Llegada hoy</span>
                                )}
                                {g.es_ultima_noche && (
                                  <span className="qc-badge amber">Última noche</span>
                                )}
                                {g.es_mix_grupo ? (
                                  <span className="qc-badge amber">Mix (pulsera)</span>
                                ) : g.permite_alcohol ? (
                                  <span className="qc-badge red">Con alcohol</span>
                                ) : (
                                  <span className="qc-badge blue">Sin alcohol</span>
                                )}
                                {g.pagantes_quinta !== null &&
                                  g.pagantes_quinta !== undefined &&
                                  g.pagantes_quinta !== g.total_pax && (
                                    <span className="qc-badge purple">
                                      5ta comida: {g.pagantes_quinta} pax
                                    </span>
                                  )}
                              </div>
                            </div>

                            {/* Alerta destacada de celíacos / restricciones */}
                            {g.tiene_restriccion && (
                              <div className="qc-diet-banner">
                                <span>🌾 COMIDA ESPECIAL:</span>
                                <span className="qc-diet-detail">
                                  {formatRestriccionCorta(
                                    g.cantidad_celiacos,
                                    g.restricciones_alimentarias
                                  )}
                                </span>
                              </div>
                            )}

                            {/* Grilla operativa: Discoteca | Hotel | Contacto */}
                            <div className="qc-info-grid">
                              {/* Discoteca / Actividades */}
                              <div className="qc-info-cell">
                                <span className="qc-info-label">🎵 Dónde están hoy</span>
                                {g.discos_hoy.length > 0 ? (
                                  <>
                                    {g.discos_hoy.map((d) => (
                                      <div key={d.asignacion_id} style={{ marginBottom: 4 }}>
                                        <div className="qc-info-main">
                                          {d.nombre}
                                          {d.horario && (
                                            <span
                                              className="qc-badge blue"
                                              style={{ marginLeft: 6 }}
                                            >
                                              {d.horario}
                                            </span>
                                          )}
                                          {d.es_opcional && (
                                            <span
                                              className="qc-badge amber"
                                              style={{ marginLeft: 6 }}
                                            >
                                              Opcional
                                            </span>
                                          )}
                                        </div>
                                        {(d.ubicacion || d.complejo) && (
                                          <div className="qc-info-sub">
                                            {[d.complejo, d.ubicacion]
                                              .filter(Boolean)
                                              .join(" · ")}
                                          </div>
                                        )}
                                        {d.maps_url && (
                                          <a
                                            href={d.maps_url}
                                            target="_blank"
                                            rel="noreferrer"
                                            className="qc-contact-link maps no-print"
                                          >
                                            📍 Ver mapa
                                          </a>
                                        )}
                                      </div>
                                    ))}
                                  </>
                                ) : (
                                  <span className="qc-info-muted">
                                    Sin discoteca asignada hoy
                                  </span>
                                )}

                                {g.otras_actividades_hoy.length > 0 && (
                                  <div
                                    style={{
                                      display: "flex",
                                      flexWrap: "wrap",
                                      gap: 4,
                                      marginTop: 4,
                                    }}
                                  >
                                    {g.otras_actividades_hoy.map((a) => (
                                      <span
                                        key={a.asignacion_id}
                                        className="qc-badge slate"
                                      >
                                        {a.nombre}
                                        {a.horario ? ` · ${a.horario}` : ""}
                                      </span>
                                    ))}
                                  </div>
                                )}
                              </div>

                              {/* Hoteles */}
                              <div className="qc-info-cell">
                                <span className="qc-info-label">🏨 Hotel</span>
                                {g.hoteles.length > 0 ? (
                                  g.hoteles.map((h, idx) => (
                                    <div key={`${h.hotel_nombre}-${idx}`} style={{ marginBottom: 4 }}>
                                      <div className="qc-info-main">
                                        {h.hotel_nombre}
                                        {h.cant_pax ? (
                                          <span style={{ fontWeight: 500, color: "#475569" }}>
                                            {" "}
                                            ({h.cant_pax} pax)
                                          </span>
                                        ) : null}
                                      </div>
                                      {h.notas && (
                                        <div className="qc-info-sub">{h.notas}</div>
                                      )}
                                      {h.origen === "empresa" && (
                                        <div className="qc-info-sub" style={{ color: "#64748b" }}>
                                          Reserva general de la empresa
                                        </div>
                                      )}
                                    </div>
                                  ))
                                ) : (
                                  <span className="qc-info-muted">
                                    Hotel pendiente de carga
                                  </span>
                                )}
                              </div>

                              {/* Contacto */}
                              <div className="qc-info-cell">
                                <span className="qc-info-label">
                                  📞 Contacto{" "}
                                  {g.contacto_origen === "grupo"
                                    ? "(Grupo)"
                                    : g.contacto_origen === "empresa"
                                    ? "(Empresa)"
                                    : ""}
                                </span>
                                {g.contacto ? (
                                  <>
                                    <div className="qc-info-main">{g.contacto}</div>
                                    <div className="qc-contact-actions no-print">
                                      {telGrupo && (
                                        <a
                                          href={`tel:${telGrupo}`}
                                          className="qc-contact-link"
                                        >
                                          📞 Llamar
                                        </a>
                                      )}
                                      {waGrupo && (
                                        <a
                                          href={waGrupo}
                                          target="_blank"
                                          rel="noreferrer"
                                          className="qc-contact-link wa"
                                        >
                                          WhatsApp
                                        </a>
                                      )}
                                    </div>
                                  </>
                                ) : (
                                  <span className="qc-info-muted">
                                    Sin número de contacto cargado
                                  </span>
                                )}
                              </div>
                            </div>

                            {g.notas_quinta_comida && (
                              <div className="qc-note-box">
                                <strong>📝 Nota:</strong> {g.notas_quinta_comida}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </article>
                  );
                })}
              </section>
            )}
          </>
        ) : (
          /* ── TAB 2: PRÓXIMAS EMPRESAS ── */
          <>
            <div className="qc-toolbar no-print" style={{ marginTop: 18 }}>
              <input
                type="search"
                className="qc-search"
                placeholder="🔍 Buscar empresa, grupo, hotel o discoteca..."
                value={busqueda}
                onChange={(e) => setBusqueda(e.target.value)}
              />
              <div className="qc-actions">
                <button
                  type="button"
                  className={`qc-chip alert ${soloDietas ? "active" : ""}`}
                  onClick={() => setSoloDietas((v) => !v)}
                >
                  🌾 Solo comidas especiales
                </button>
                <label
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 6,
                    fontSize: "0.84rem",
                    fontWeight: 600,
                    color: "#334155",
                    cursor: "pointer",
                  }}
                >
                  <input
                    type="checkbox"
                    checked={incluirPasadas}
                    onChange={(e) => setIncluirPasadas(e.target.checked)}
                  />
                  Incluir finalizadas
                </label>
              </div>
            </div>

            {proximasFiltradas.length === 0 ? (
              <div className="qc-empty">
                <div className="qc-empty-icon">📋</div>
                <p className="qc-empty-title">
                  No hay empresas con Quinta Comida para mostrar
                </p>
                <p style={{ margin: 0, fontSize: "0.88rem" }}>
                  Probá activando "Incluir finalizadas" o cambiando el buscador.
                </p>
              </div>
            ) : (
              <section className="qc-agenda-grid">
                {proximasFiltradas.map((g) => {
                  const wa = linkWhatsApp(g.contacto);
                  const diaIr =
                    g.estado === "activa_hoy" ? hoyISO : g.fecha_entrada || hoyISO;

                  return (
                    <article
                      key={g.id}
                      className={`qc-agenda-card ${g.tiene_restriccion ? "has-alert" : ""}`}
                    >
                      <div
                        style={{
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "flex-start",
                          gap: 8,
                        }}
                      >
                        <div>
                          <div
                            style={{
                              fontSize: "1.05rem",
                              fontWeight: 800,
                              color: "#0f172a",
                            }}
                          >
                            {g.empresa_nombre}
                          </div>
                          <div
                            style={{
                              fontSize: "0.84rem",
                              color: "#475569",
                              fontWeight: 600,
                            }}
                          >
                            {g.nombre}
                          </div>
                        </div>
                        <span
                          className={`qc-badge ${
                            g.estado === "activa_hoy"
                              ? "green"
                              : g.estado === "proxima"
                              ? "blue"
                              : "slate"
                          }`}
                        >
                          {g.estado === "activa_hoy"
                            ? "Activa hoy"
                            : g.estado === "proxima"
                            ? "Próxima"
                            : "Finalizada"}
                        </span>
                      </div>

                      <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                        <span className="qc-badge slate">
                          📅 {formatFechaCorta(g.fecha_entrada)} →{" "}
                          {formatFechaCorta(g.fecha_salida)}
                        </span>
                        <span
                          className="qc-badge"
                          style={{ background: "#0f172a", color: "#fff" }}
                        >
                          {g.total_pax} PAX
                        </span>
                      </div>

                      <div style={{ fontSize: "0.84rem", color: "#334155" }}>
                        {formatDesglosePax(g.estudiantes, g.padres, g.staff)}
                      </div>

                      {g.tiene_restriccion && (
                        <div className="qc-diet-banner" style={{ marginBottom: 0, padding: "7px 10px", fontSize: "0.82rem" }}>
                          <span>
                            🌾 {formatRestriccionCorta(g.cantidad_celiacos, g.restricciones_alimentarias)}
                          </span>
                        </div>
                      )}

                      <div style={{ fontSize: "0.84rem", color: "#334155" }}>
                        <strong>🏨 Hotel:</strong>{" "}
                        {g.hoteles.length > 0
                          ? g.hoteles.map((h) => h.hotel_nombre).join(", ")
                          : "Pendiente de carga"}
                      </div>

                      <div style={{ fontSize: "0.84rem", color: "#334155" }}>
                        <strong>📞 Contacto:</strong>{" "}
                        {g.contacto || "Sin cargar"}
                        {wa && (
                          <a
                            href={wa}
                            target="_blank"
                            rel="noreferrer"
                            style={{
                              marginLeft: 8,
                              color: "#15803d",
                              fontWeight: 700,
                              textDecoration: "none",
                            }}
                          >
                            WhatsApp ↗
                          </a>
                        )}
                      </div>

                      {g.discos_programadas.length > 0 && (
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 4 }}>
                          {g.discos_programadas.slice(0, 4).map((d, idx) => (
                            <span
                              key={`${d.fecha}-${d.nombre}-${idx}`}
                              className="qc-badge purple"
                            >
                              {formatFechaCorta(d.fecha)} · {d.nombre}
                            </span>
                          ))}
                          {g.discos_programadas.length > 4 && (
                            <span className="qc-badge slate">
                              +{g.discos_programadas.length - 4} más
                            </span>
                          )}
                        </div>
                      )}

                      {g.notas_quinta_comida && (
                        <div className="qc-note-box" style={{ marginTop: 0 }}>
                          {g.notas_quinta_comida}
                        </div>
                      )}

                      <button
                        type="button"
                        className="qc-btn-action"
                        style={{ marginTop: "auto", justifyContent: "center" }}
                        onClick={() => {
                          setFecha(diaIr);
                          setTab("dia");
                        }}
                      >
                        Ver día a día ({formatFechaCorta(diaIr)}) →
                      </button>
                    </article>
                  );
                })}
              </section>
            )}
          </>
        )}
      </main>
    </div>
  );
}
