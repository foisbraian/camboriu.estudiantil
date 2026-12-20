import { useState, useEffect, useCallback, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import api from "../api";
import "./quintaComida.css";

function formatFechaCorta(iso) {
  if (!iso) return "—";
  const [y, m, d] = String(iso).split("-").map(Number);
  if (!y || !m || !d) return iso;
  return new Date(y, m - 1, d).toLocaleDateString("es-AR", {
    day: "2-digit",
    month: "2-digit",
    year: "2-digit",
  });
}

function formatDesglosePax(est, pad, staff) {
  return `${est} chicos · ${pad} padres · ${staff} staff`;
}

export default function AdminQuintaComida() {
  const navigate = useNavigate();
  const [linkInfo, setLinkInfo] = useState(null);
  const [nombreLink, setNombreLink] = useState("");
  const [gruposData, setGruposData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [copiado, setCopiado] = useState(false);
  const [guardandoLink, setGuardandoLink] = useState(false);
  const [regenerando, setRegenerando] = useState(false);
  const [feedback, setFeedback] = useState(null);

  // Filtros
  const [busqueda, setBusqueda] = useState("");
  const [filtroEstado, setFiltroEstado] = useState("todos"); // todos | activa_hoy | proxima | finalizada | alertas

  // Modal de edición rápida
  const [editGrupo, setEditGrupo] = useState(null);
  const [editForm, setEditForm] = useState({
    cantidad_celiacos: 0,
    restricciones_alimentarias: "",
    notas_quinta_comida: "",
    contacto_grupo: "",
    empresa_numero_contacto: "",
    pagantes_finales_quinta_comida: "",
  });
  const [guardandoGrupo, setGuardandoGrupo] = useState(false);

  const cargar = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [linkRes, gruposRes] = await Promise.all([
        api.get("/quinta-comida/link"),
        api.get("/quinta-comida/admin/grupos"),
      ]);
      setLinkInfo(linkRes.data);
      setNombreLink(linkRes.data?.nombre || "Proveedores Quinta Comida");
      setGruposData(gruposRes.data);
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Error al cargar la gestión de Quinta Comida."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    cargar();
  }, [cargar]);

  const urlPublica = useMemo(() => {
    if (!linkInfo?.token) return "";
    return `${window.location.origin}/quinta-comida/${linkInfo.token}`;
  }, [linkInfo?.token]);

  const mostrarFeedback = (type, text) => {
    setFeedback({ type, text });
    setTimeout(() => setFeedback(null), 3000);
  };

  const copiarLink = async () => {
    if (!urlPublica) return;
    try {
      await navigator.clipboard.writeText(urlPublica);
      setCopiado(true);
      mostrarFeedback("success", "Link copiado al portapapeles.");
      setTimeout(() => setCopiado(false), 2200);
    } catch {
      window.prompt("Copiá el link para proveedores:", urlPublica);
    }
  };

  const guardarNombreLink = async (e) => {
    e.preventDefault();
    if (!nombreLink.trim()) return;
    setGuardandoLink(true);
    try {
      const res = await api.put("/quinta-comida/link", {
        nombre: nombreLink.trim(),
      });
      setLinkInfo(res.data);
      mostrarFeedback("success", "Nombre actualizado.");
    } catch (err) {
      mostrarFeedback(
        "error",
        err.response?.data?.detail || "No se pudo actualizar el nombre."
      );
    } finally {
      setGuardandoLink(false);
    }
  };

  const toggleActivo = async () => {
    if (!linkInfo) return;
    try {
      const res = await api.put("/quinta-comida/link", {
        activo: !linkInfo.activo,
      });
      setLinkInfo(res.data);
      mostrarFeedback(
        "success",
        res.data.activo
          ? "Link reactivado para proveedores."
          : "Link pausado temporalmente."
      );
    } catch (err) {
      mostrarFeedback(
        "error",
        err.response?.data?.detail || "No se pudo cambiar el estado."
      );
    }
  };

  const regenerarToken = async () => {
    const ok = window.confirm(
      "¿Generar un nuevo link? El link anterior dejará de funcionar inmediatamente para los proveedores que lo tengan guardado."
    );
    if (!ok) return;
    setRegenerando(true);
    try {
      const res = await api.post("/quinta-comida/link/regenerar");
      setLinkInfo(res.data);
      mostrarFeedback("success", "Nuevo link generado. Acordate de compartirlo.");
    } catch (err) {
      mostrarFeedback(
        "error",
        err.response?.data?.detail || "No se pudo regenerar el link."
      );
    } finally {
      setRegenerando(false);
    }
  };

  const abrirEdicion = (g) => {
    setEditGrupo(g);
    setEditForm({
      cantidad_celiacos: g.cantidad_celiacos ?? 0,
      restricciones_alimentarias: g.restricciones_alimentarias || "",
      notas_quinta_comida: g.notas_quinta_comida || "",
      contacto_grupo: g.contacto_grupo || "",
      empresa_numero_contacto: g.empresa_numero_contacto || "",
      pagantes_finales_quinta_comida:
        g.pagantes_quinta !== null && g.pagantes_quinta !== undefined
          ? String(g.pagantes_quinta)
          : "",
    });
  };

  const guardarEdicionGrupo = async (e) => {
    e.preventDefault();
    if (!editGrupo) return;
    setGuardandoGrupo(true);
    try {
      const payload = {
        cantidad_celiacos: Number(editForm.cantidad_celiacos) || 0,
        restricciones_alimentarias: editForm.restricciones_alimentarias.trim() || null,
        notas_quinta_comida: editForm.notas_quinta_comida.trim() || null,
        contacto_grupo: editForm.contacto_grupo.trim() || null,
        empresa_numero_contacto: editForm.empresa_numero_contacto.trim() || null,
        pagantes_finales_quinta_comida:
          editForm.pagantes_finales_quinta_comida.trim() === ""
            ? null
            : parseInt(editForm.pagantes_finales_quinta_comida, 10),
      };
      await api.patch(`/quinta-comida/admin/grupos/${editGrupo.id}`, payload);
      setEditGrupo(null);
      mostrarFeedback("success", "Datos de Quinta Comida guardados.");
      cargar();
    } catch (err) {
      mostrarFeedback(
        "error",
        err.response?.data?.detail || "Error al guardar los datos del grupo."
      );
    } finally {
      setGuardandoGrupo(false);
    }
  };

  const gruposFiltrados = useMemo(() => {
    const lista = gruposData?.grupos || [];
    const q = busqueda.trim().toLowerCase();
    return lista.filter((g) => {
      if (filtroEstado === "activa_hoy" && g.estado !== "activa_hoy") return false;
      if (filtroEstado === "proxima" && g.estado !== "proxima") return false;
      if (filtroEstado === "finalizada" && g.estado !== "finalizada") return false;
      if (
        filtroEstado === "alertas" &&
        g.contacto &&
        g.hoteles.length > 0 &&
        !g.tiene_restriccion
      ) {
        return false;
      }
      if (!q) return true;
      const haystack = [
        g.empresa_nombre,
        g.nombre,
        g.restricciones_alimentarias,
        g.notas_quinta_comida,
        g.contacto,
        ...g.hoteles.map((h) => h.hotel_nombre),
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [gruposData, busqueda, filtroEstado]);

  if (loading && !gruposData) {
    return (
      <div style={{ padding: 32, maxWidth: 1120, margin: "0 auto" }}>
        Cargando gestión de Quinta Comida...
      </div>
    );
  }

  return (
    <div style={{ padding: "28px 20px 60px", maxWidth: 1120, margin: "0 auto" }}>
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          alignItems: "center",
          gap: 12,
          marginBottom: 18,
        }}
      >
        <div>
          <h1 style={{ margin: 0, fontSize: "1.6rem", color: "#0f172a" }}>
            🍽️ Quinta Comida — Proveedores
          </h1>
          <p style={{ margin: "4px 0 0", color: "#64748b", fontSize: "0.92rem" }}>
            Compartí el link especial con proveedores y cargá celíacos, dietas, notas o teléfonos de contacto.
          </p>
        </div>
        <button
          type="button"
          className="qc-btn-action"
          onClick={cargar}
        >
          ↻ Actualizar
        </button>
      </div>

      {error && (
        <div
          style={{
            background: "#fee2e2",
            color: "#991b1b",
            border: "1px solid #fecaca",
            padding: "10px 14px",
            borderRadius: 10,
            marginBottom: 14,
            fontWeight: 600,
          }}
        >
          {error}
        </div>
      )}

      {feedback && (
        <div
          style={{
            background: feedback.type === "success" ? "#dcfce7" : "#fee2e2",
            color: feedback.type === "success" ? "#166534" : "#991b1b",
            border: `1px solid ${feedback.type === "success" ? "#bbf7d0" : "#fecaca"}`,
            padding: "10px 14px",
            borderRadius: 10,
            marginBottom: 14,
            fontWeight: 600,
          }}
        >
          {feedback.text}
        </div>
      )}

      {/* ── Tarjeta del Link Especial ── */}
      {linkInfo && (
        <section
          style={{
            background: "#ffffff",
            border: "1px solid #cbd5e1",
            borderRadius: 16,
            padding: 20,
            boxShadow: "0 4px 12px rgba(15,23,42,0.05)",
            marginBottom: 20,
          }}
        >
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              justifyContent: "space-between",
              alignItems: "center",
              gap: 10,
              marginBottom: 12,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <h2 style={{ margin: 0, fontSize: "1.1rem", color: "#0f172a" }}>
                🔗 Link especial para proveedores
              </h2>
              <span
                className={`qc-badge ${linkInfo.activo ? "green" : "red"}`}
              >
                {linkInfo.activo ? "Activo" : "Pausado"}
              </span>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button
                type="button"
                className="qc-btn-action"
                onClick={toggleActivo}
              >
                {linkInfo.activo ? "⏸ Pausar link" : "▶ Reactivar link"}
              </button>
              <button
                type="button"
                className="qc-btn-action"
                onClick={regenerarToken}
                disabled={regenerando}
              >
                {regenerando ? "Regenerando..." : "🔄 Regenerar link"}
              </button>
            </div>
          </div>

          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: 8,
              alignItems: "center",
              marginBottom: 14,
            }}
          >
            <input
              type="text"
              readOnly
              value={urlPublica}
              onFocus={(e) => e.target.select()}
              style={{
                flex: "1 1 320px",
                height: 40,
                padding: "0 12px",
                borderRadius: 10,
                border: "1px solid #cbd5e1",
                background: "#f8fafc",
                color: "#0f172a",
                fontFamily: "monospace",
                fontSize: "0.86rem",
              }}
            />
            <button
              type="button"
              className="qc-btn-action wa"
              onClick={copiarLink}
            >
              {copiado ? "✓ Copiado" : "📋 Copiar link"}
            </button>
            <a
              href={urlPublica}
              target="_blank"
              rel="noreferrer"
              className="qc-btn-action"
              style={{ textDecoration: "none" }}
            >
              Abrir vista ↗
            </a>
          </div>

          <form
            onSubmit={guardarNombreLink}
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: 8,
              alignItems: "center",
            }}
          >
            <label
              style={{ fontSize: "0.84rem", fontWeight: 600, color: "#475569" }}
            >
              Título visible:
            </label>
            <input
              type="text"
              value={nombreLink}
              onChange={(e) => setNombreLink(e.target.value)}
              style={{
                flex: "0 1 280px",
                height: 36,
                padding: "0 10px",
                borderRadius: 8,
                border: "1px solid #cbd5e1",
                fontSize: "0.88rem",
              }}
            />
            <button
              type="submit"
              className="qc-btn-action"
              disabled={guardandoLink}
              style={{ height: 36 }}
            >
              {guardandoLink ? "Guardando..." : "Guardar título"}
            </button>
          </form>
        </section>
      )}

      {/* ── KPIs de control ── */}
      {gruposData && (
        <section
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))",
            gap: 12,
            marginBottom: 18,
          }}
        >
          <div className="qc-kpi">
            <div className="qc-kpi-label">Activos hoy</div>
            <div className="qc-kpi-val">{gruposData.activos_hoy}</div>
            <div className="qc-kpi-sub">de {gruposData.total_grupos} grupos con 5ta</div>
          </div>
          <div className="qc-kpi">
            <div className="qc-kpi-label">Próximos</div>
            <div className="qc-kpi-val">{gruposData.proximos}</div>
            <div className="qc-kpi-sub">con fecha futura</div>
          </div>
          <div className={`qc-kpi ${gruposData.con_restricciones > 0 ? "alert" : ""}`}>
            <div className="qc-kpi-label">Comidas especiales</div>
            <div className="qc-kpi-val">{gruposData.con_restricciones}</div>
            <div className="qc-kpi-sub">grupos marcados</div>
          </div>
          <div className="qc-kpi">
            <div className="qc-kpi-label">Sin contacto</div>
            <div className="qc-kpi-val" style={{ color: gruposData.sin_contacto > 0 ? "#d97706" : "#16a34a" }}>
              {gruposData.sin_contacto}
            </div>
            <div className="qc-kpi-sub">falta teléfono</div>
          </div>
          <div className="qc-kpi">
            <div className="qc-kpi-label">Sin hotel</div>
            <div className="qc-kpi-val" style={{ color: gruposData.sin_hotel > 0 ? "#d97706" : "#16a34a" }}>
              {gruposData.sin_hotel}
            </div>
            <div className="qc-kpi-sub">cargar en anotación/hotel</div>
          </div>
        </section>
      )}

      {/* ── Filtros ── */}
      <div className="qc-toolbar" style={{ marginBottom: 14 }}>
        <input
          type="search"
          className="qc-search"
          placeholder="🔍 Buscar empresa, grupo, hotel o comida especial..."
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
        />
        <div className="qc-actions">
          {[
            { id: "todos", label: "Todos" },
            { id: "activa_hoy", label: "Activos hoy" },
            { id: "proxima", label: "Próximos" },
            { id: "finalizada", label: "Finalizados" },
            { id: "alertas", label: "Comidas especiales / faltantes" },
          ].map((f) => (
            <button
              key={f.id}
              type="button"
              className={`qc-chip ${filtroEstado === f.id ? "active" : ""}`}
              onClick={() => setFiltroEstado(f.id)}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {/* ── Tabla de grupos con Quinta Comida ── */}
      {gruposFiltrados.length === 0 ? (
        <div className="qc-empty">
          <div className="qc-empty-icon">🍽️</div>
          <p className="qc-empty-title">No hay grupos con Quinta Comida para este filtro</p>
          <p style={{ margin: 0, fontSize: "0.88rem" }}>
            Para que una empresa aparezca acá, marcá la casilla <strong>"Quinta Comida"</strong> dentro de su grupo en{" "}
            <strong>Empresas</strong>.
          </p>
        </div>
      ) : (
        <div
          style={{
            background: "#ffffff",
            border: "1px solid #e2e8f0",
            borderRadius: 16,
            overflowX: "auto",
            boxShadow: "0 2px 6px rgba(15,23,42,0.04)",
          }}
        >
          <table
            style={{
              width: "100%",
              borderCollapse: "collapse",
              fontSize: "0.88rem",
            }}
          >
            <thead>
              <tr
                style={{
                  background: "#f8fafc",
                  borderBottom: "1px solid #e2e8f0",
                  textAlign: "left",
                  color: "#475569",
                  fontSize: "0.75rem",
                  textTransform: "uppercase",
                  letterSpacing: "0.04em",
                }}
              >
                <th style={{ padding: "12px 14px" }}>Empresa / Grupo</th>
                <th style={{ padding: "12px 14px" }}>Estadía</th>
                <th style={{ padding: "12px 14px" }}>PAX</th>
                <th style={{ padding: "12px 14px" }}>Comidas especiales</th>
                <th style={{ padding: "12px 14px" }}>Hotel</th>
                <th style={{ padding: "12px 14px" }}>Contacto</th>
                <th style={{ padding: "12px 14px", textAlign: "right" }}>Acciones</th>
              </tr>
            </thead>
            <tbody>
              {gruposFiltrados.map((g) => (
                <tr
                  key={g.id}
                  style={{ borderBottom: "1px solid #f1f5f9", verticalAlign: "top" }}
                >
                  <td style={{ padding: "12px 14px" }}>
                    <div style={{ fontWeight: 800, color: "#0f172a" }}>
                      {g.empresa_nombre}
                    </div>
                    <div style={{ color: "#475569", fontSize: "0.82rem" }}>
                      {g.nombre}
                    </div>
                    <div style={{ marginTop: 4 }}>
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
                  </td>
                  <td style={{ padding: "12px 14px", whiteSpace: "nowrap" }}>
                    {formatFechaCorta(g.fecha_entrada)} →{" "}
                    {formatFechaCorta(g.fecha_salida)}
                  </td>
                  <td style={{ padding: "12px 14px" }}>
                    <div style={{ fontWeight: 800 }}>{g.total_pax} PAX</div>
                    <div style={{ fontSize: "0.78rem", color: "#64748b" }}>
                      {formatDesglosePax(g.estudiantes, g.padres, g.staff)}
                    </div>
                    {g.pagantes_quinta !== null && g.pagantes_quinta !== undefined && (
                      <div style={{ fontSize: "0.76rem", color: "#6d28d9", fontWeight: 700, marginTop: 2 }}>
                        5ta comida: {g.pagantes_quinta} pax
                      </div>
                    )}
                  </td>
                  <td style={{ padding: "12px 14px", maxWidth: 220 }}>
                    {g.tiene_restriccion ? (
                      <div>
                        {g.cantidad_celiacos > 0 && (
                          <span className="qc-badge red" style={{ marginBottom: 4 }}>
                            🌾 {g.cantidad_celiacos}{" "}
                            {g.cantidad_celiacos === 1 ? "celíaco" : "celíacos"}
                          </span>
                        )}
                        {g.restricciones_alimentarias && (
                          <div style={{ fontSize: "0.8rem", color: "#881337" }}>
                            {g.restricciones_alimentarias}
                          </div>
                        )}
                      </div>
                    ) : (
                      <span style={{ color: "#94a3b8", fontSize: "0.8rem" }}>
                        Sin cargar
                      </span>
                    )}
                    {g.notas_quinta_comida && (
                      <div style={{ fontSize: "0.76rem", color: "#92400e", marginTop: 4 }}>
                        📝 {g.notas_quinta_comida}
                      </div>
                    )}
                  </td>
                  <td style={{ padding: "12px 14px", maxWidth: 190 }}>
                    {g.hoteles.length > 0 ? (
                      g.hoteles.map((h, i) => (
                        <div key={`${h.hotel_nombre}-${i}`} style={{ fontSize: "0.82rem" }}>
                          {h.hotel_nombre}
                        </div>
                      ))
                    ) : (
                      <span className="qc-badge amber">Sin hotel</span>
                    )}
                  </td>
                  <td style={{ padding: "12px 14px", whiteSpace: "nowrap" }}>
                    {g.contacto ? (
                      <div>
                        <div style={{ fontWeight: 600 }}>{g.contacto}</div>
                        <div style={{ fontSize: "0.74rem", color: "#64748b" }}>
                          {g.contacto_origen === "grupo" ? "Del grupo" : "De la empresa"}
                        </div>
                      </div>
                    ) : (
                      <span className="qc-badge amber">Sin contacto</span>
                    )}
                  </td>
                  <td style={{ padding: "12px 14px", textAlign: "right", whiteSpace: "nowrap" }}>
                    <div style={{ display: "inline-flex", gap: 6 }}>
                      <button
                        type="button"
                        className="qc-btn-action"
                        style={{ height: 32, padding: "0 10px", fontSize: "0.8rem" }}
                        onClick={() => abrirEdicion(g)}
                      >
                        ✏️ Editar
                      </button>
                      <button
                        type="button"
                        className="qc-btn-action"
                        style={{ height: 32, padding: "0 10px", fontSize: "0.8rem" }}
                        onClick={() => navigate(`/empresas/${g.empresa_id}`)}
                      >
                        Empresa
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* ── Modal edición rápida ── */}
      {editGrupo && (
        <div
          onClick={() => setEditGrupo(null)}
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(15,23,42,0.55)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1200,
            padding: 16,
          }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            style={{
              background: "#ffffff",
              borderRadius: 16,
              padding: 24,
              width: "100%",
              maxWidth: 480,
              boxShadow: "0 20px 45px rgba(15,23,42,0.25)",
              maxHeight: "90vh",
              overflowY: "auto",
            }}
          >
            <h3 style={{ margin: "0 0 4px", color: "#0f172a" }}>
              {editGrupo.empresa_nombre} — {editGrupo.nombre}
            </h3>
            <p style={{ margin: "0 0 16px", fontSize: "0.84rem", color: "#64748b" }}>
              Estos datos se reflejan al instante en el link de proveedores.
            </p>

            <form
              onSubmit={guardarEdicionGrupo}
              style={{ display: "flex", flexDirection: "column", gap: 12 }}
            >
              <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: "0.84rem", fontWeight: 600 }}>
                🌾 Cantidad de celíacos
                <input
                  type="number"
                  min={0}
                  value={editForm.cantidad_celiacos}
                  onChange={(e) =>
                    setEditForm((prev) => ({
                      ...prev,
                      cantidad_celiacos: e.target.value,
                    }))
                  }
                  style={{ height: 38, padding: "0 10px", borderRadius: 8, border: "1px solid #cbd5e1" }}
                />
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: "0.84rem", fontWeight: 600 }}>
                Otras restricciones / dietas especiales (opcional)
                <input
                  type="text"
                  placeholder="Ej: 2 vegetarianos, 1 sin lactosa, 1 alérgico al maní"
                  value={editForm.restricciones_alimentarias}
                  onChange={(e) =>
                    setEditForm((prev) => ({
                      ...prev,
                      restricciones_alimentarias: e.target.value,
                    }))
                  }
                  style={{ height: 38, padding: "0 10px", borderRadius: 8, border: "1px solid #cbd5e1" }}
                />
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: "0.84rem", fontWeight: 600 }}>
                Teléfono de contacto del grupo (si es distinto al de la empresa)
                <input
                  type="text"
                  placeholder="Ej: +54 9 11 1234-5678 (Coordinador)"
                  value={editForm.contacto_grupo}
                  onChange={(e) =>
                    setEditForm((prev) => ({
                      ...prev,
                      contacto_grupo: e.target.value,
                    }))
                  }
                  style={{ height: 38, padding: "0 10px", borderRadius: 8, border: "1px solid #cbd5e1" }}
                />
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: "0.84rem", fontWeight: 600 }}>
                Teléfono general de la empresa ({editGrupo.empresa_nombre})
                <input
                  type="text"
                  placeholder="Ej: +54 9 351 123-4567"
                  value={editForm.empresa_numero_contacto}
                  onChange={(e) =>
                    setEditForm((prev) => ({
                      ...prev,
                      empresa_numero_contacto: e.target.value,
                    }))
                  }
                  style={{ height: 38, padding: "0 10px", borderRadius: 8, border: "1px solid #cbd5e1" }}
                />
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: "0.84rem", fontWeight: 600 }}>
                PAX específicos de Quinta Comida (dejar vacío si son todos: {editGrupo.total_pax})
                <input
                  type="number"
                  min={0}
                  placeholder={`Default: ${editGrupo.total_pax}`}
                  value={editForm.pagantes_finales_quinta_comida}
                  onChange={(e) =>
                    setEditForm((prev) => ({
                      ...prev,
                      pagantes_finales_quinta_comida: e.target.value,
                    }))
                  }
                  style={{ height: 38, padding: "0 10px", borderRadius: 8, border: "1px solid #cbd5e1" }}
                />
              </label>

              <label style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: "0.84rem", fontWeight: 600 }}>
                📝 Nota para proveedores (opcional)
                <textarea
                  rows={3}
                  placeholder="Ej: Salen temprano de la disco, entregar separado los celíacos..."
                  value={editForm.notas_quinta_comida}
                  onChange={(e) =>
                    setEditForm((prev) => ({
                      ...prev,
                      notas_quinta_comida: e.target.value,
                    }))
                  }
                  style={{ padding: 10, borderRadius: 8, border: "1px solid #cbd5e1", fontFamily: "inherit" }}
                />
              </label>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 6 }}>
                <button
                  type="button"
                  className="qc-btn-action"
                  onClick={() => setEditGrupo(null)}
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  className="qc-btn-action wa"
                  disabled={guardandoGrupo}
                >
                  {guardandoGrupo ? "Guardando..." : "Guardar cambios"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
