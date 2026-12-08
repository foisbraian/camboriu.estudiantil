import { useEffect, useState, useCallback } from "react";
import { useParams, Link } from "react-router-dom";
import api, { BASE_URL } from "../api";

const TIPO_META = {
  DISCO:      { emoji: "\uD83C\uDF89", color: "#a855f7", bg: "rgba(168,85,247,0.15)" },
  PARQUE:     { emoji: "\uD83C\uDF61", color: "#22c55e", bg: "rgba(34,197,94,0.13)" },
  CAMPAMENTO: { emoji: "\u26FA", color: "#f97316", bg: "rgba(249,115,22,0.13)" },
  ZACARIAS:   { emoji: "\uD83C\uDF32", color: "#16a34a", bg: "rgba(22,163,74,0.13)" },
  POOL:       { emoji: "\uD83C\uDF0A", color: "#38bdf8", bg: "rgba(56,189,248,0.13)" },
  CENA:       { emoji: "\uD83C\uDF7D\uFE0F", color: "#fb923c", bg: "rgba(251,146,60,0.13)" },
  BIENVENIDA: { emoji: "\uD83E\uDD1D", color: "#facc15", bg: "rgba(250,204,21,0.13)" },
  SURF:       { emoji: "\uD83C\uDFC4", color: "#06b6d4", bg: "rgba(6,182,212,0.13)" },
  DEFAULT:    { emoji: "\uD83C\uDFAB", color: "#94a3b8", bg: "rgba(148,163,184,0.1)" },
};

const COMIDA_META = {
  almuerzo:  { emoji: "🍽️", color: "#16a34a", bg: "rgba(22,163,74,0.13)" },
  cena:      { emoji: "🌙", color: "#6366f1", bg: "rgba(99,102,241,0.13)" },
  desayuno:  { emoji: "☕", color: "#f59e0b", bg: "rgba(245,158,11,0.13)" },
  default:   { emoji: "🍴", color: "#94a3b8", bg: "rgba(148,163,184,0.1)" },
};

function getComidaMeta(tipo) {
  return COMIDA_META[(tipo || "").toLowerCase()] || COMIDA_META.default;
}

function getMeta(tipo) {
  return TIPO_META[(tipo || "").toUpperCase()] || TIPO_META.DEFAULT;
}

function formatFecha(isoDate) {
  if (!isoDate) return "";
  const d = new Date(isoDate + "T12:00:00");
  return d.toLocaleDateString("es-AR", {
    weekday: "long", day: "numeric", month: "long", year: "numeric",
  });
}

function getLocationInfo({ complejo, ubicacion, mapsUrl, fallbackLugar }) {
  const isUrl = (val) => /^https?:\/\//i.test(String(val || "").trim());
  const compClean = (complejo || "").trim();
  const ubicClean = (ubicacion || "").trim();
  const mapsClean = (mapsUrl || "").trim();
  const lugarClean = (fallbackLugar || "").trim();

  const ubicText = ubicClean && !isUrl(ubicClean) ? ubicClean : "";
  const displayText = [compClean, ubicText].filter(Boolean).join(" · ");

  let mapsHref = null;
  if (mapsClean && isUrl(mapsClean)) {
    mapsHref = mapsClean;
  } else if (ubicClean && isUrl(ubicClean)) {
    mapsHref = ubicClean;
  } else {
    const query = [compClean || lugarClean, ubicText].filter(Boolean).join(", ");
    if (query) {
      mapsHref = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`;
    }
  }

  return { compClean, ubicText, displayText, mapsHref };
}

function Tag({ children, color }) {
  return (
    <span style={{
      background: color + "18",
      border: "1px solid " + color + "30",
      color,
      borderRadius: 999,
      padding: "2px 8px",
      fontSize: "0.72rem",
      fontWeight: 600,
    }}>
      {children}
    </span>
  );
}

function InfoPill({ label, value, fullWidth }) {
  return (
    <div style={{
      background: "rgba(255,255,255,0.04)",
      border: "1px solid rgba(255,255,255,0.08)",
      borderRadius: 10,
      padding: "6px 10px",
      gridColumn: fullWidth ? "1 / -1" : undefined,
    }}>
      <div style={{ color: "#64748b", fontSize: "0.65rem", textTransform: "uppercase", letterSpacing: "0.05em", marginBottom: 2 }}>
        {label}
      </div>
      <div style={{ color: "white", fontWeight: 600, fontSize: "0.82rem", lineHeight: 1.2 }}>
        {value}
      </div>
    </div>
  );
}

function SectionLabel({ text, count, color }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
      <span style={{ color, fontWeight: 700, fontSize: "0.8rem", textTransform: "uppercase", letterSpacing: "0.08em" }}>
        {text}
      </span>
      <span style={{ background: color + "20", color, borderRadius: 999, padding: "1px 8px", fontSize: "0.72rem", fontWeight: 700 }}>
        {count}
      </span>
      <div style={{ flex: 1, height: 1, background: "rgba(255,255,255,0.06)" }} />
    </div>
  );
}

function QRModal({ voucher, onClose }) {
  const meta = getMeta(voucher.tipo);
  const qrUrl = voucher.token
    ? BASE_URL + "/vouchers/qr-token/" + voucher.token
    : BASE_URL + "/vouchers/qr/" + voucher.asignacion_id;
  const paxCount = voucher.estudiantes ?? voucher.pax ?? 0;
  const padresCount = voucher.padres ?? 0;
  const staffCount = voucher.staff ?? 0;
  const loc = getLocationInfo({
    complejo: voucher.complejo,
    ubicacion: voucher.ubicacion,
    mapsUrl: voucher.maps_url,
  });

  useEffect(() => {
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = ""; };
  }, []);

  return (
    <div onClick={onClose} style={{
      position: "fixed", inset: 0,
      background: "rgba(0,0,0,0.92)",
      backdropFilter: "blur(8px)",
      WebkitBackdropFilter: "blur(8px)",
      zIndex: 1000,
      display: "flex",
      flexDirection: "column",
      alignItems: "center",
      justifyContent: "center",
      padding: "24px 20px",
      overflowY: "auto",
    }}>
      <div onClick={(e) => e.stopPropagation()} style={{
        background: "linear-gradient(160deg, #0f172a 0%, #1e293b 100%)",
        border: "1px solid " + meta.color + "40",
        borderRadius: 24,
        padding: "20px 16px",
        width: "100%",
        maxWidth: 380,
        boxShadow: "0 0 60px " + meta.color + "30, 0 32px 64px rgba(0,0,0,0.6)",
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 12,
        maxHeight: "95vh",
        overflowY: "auto"
      }}>
        {/* Badge + title */}
        <div style={{ textAlign: "center", width: "100%" }}>
          <div style={{
            display: "inline-flex", alignItems: "center", gap: 6,
            background: meta.bg, border: "1px solid " + meta.color + "50",
            borderRadius: 999, padding: "4px 12px", marginBottom: 6,
          }}>
            <span style={{ fontSize: "1rem" }}>{meta.emoji}</span>
            <span style={{ color: meta.color, fontWeight: 700, fontSize: "0.8rem", letterSpacing: "0.05em", textTransform: "uppercase" }}>
              {voucher.tipo}
            </span>
          </div>
          {voucher.es_padre && (
            <div style={{ marginBottom: 6 }}>
              <span style={{
                display: "inline-block",
                background: "rgba(168,85,247,0.18)",
                border: "1px solid rgba(192,132,252,0.45)",
                color: "#e9d5ff",
                borderRadius: 999,
                padding: "2px 10px",
                fontSize: "0.72rem",
                fontWeight: 700,
                letterSpacing: "0.05em",
              }}>
                🔗 QR PADRE · {voucher.grupos_count || voucher.grupos_detalle?.length} GRUPOS
              </span>
            </div>
          )}
          <h2 style={{ margin: 0, color: "white", fontSize: "1.25rem", fontWeight: 800, lineHeight: 1.1 }}>
            {voucher.evento}
          </h2>
          {voucher.tematica && (
            <p style={{ margin: "2px 0 0", color: "#94a3b8", fontSize: "0.8rem" }}>
              {voucher.tematica}
            </p>
          )}
        </div>

        {/* QR */}
        <div style={{
          background: "white", borderRadius: 16, padding: 8,
          width: "100%", maxWidth: 220,
          boxShadow: "0 8px 32px rgba(0,0,0,0.4)",
          flexShrink: 0
        }}>
          {voucher.usado ? (
            <div style={{
              aspectRatio: "1", display: "flex", flexDirection: "column",
              alignItems: "center", justifyContent: "center", gap: 12,
              color: "#ef4444", background: "#fef2f2", borderRadius: 12,
            }}>
              <span style={{ fontSize: "3rem" }}>&#x2717;</span>
              <span style={{ fontWeight: 700, fontSize: "1rem" }}>Voucher ya utilizado</span>
              {voucher.fecha_uso && (
                <span style={{ fontSize: "0.8rem", color: "#94a3b8" }}>
                  {voucher.fecha_uso.slice(0, 16).replace("T", " ")}
                </span>
              )}
            </div>
          ) : (
            <img src={qrUrl} alt="QR Voucher" style={{ width: "100%", height: "auto", display: "block", borderRadius: 8 }} />
          )}
        </div>

        {/* Info grid */}
        <div style={{ width: "100%", display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
          <InfoPill label="Fecha" value={formatFecha(voucher.fecha)} fullWidth />
          {voucher.empresa && <InfoPill label="Empresa" value={voucher.empresa} />}
          <InfoPill label={voucher.es_padre ? "Grupos" : "Grupo"} value={voucher.grupo} />
          <div style={{ gridColumn: "1 / -1", display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
            <InfoPill label="PAX" value={paxCount} />
            <InfoPill label="Padres" value={padresCount} />
            <InfoPill label="Staff" value={staffCount} />
          </div>
          {voucher.horario && <InfoPill label="Horario" value={voucher.horario} />}
          {voucher.comida && <InfoPill label="Acceso" value={voucher.comida} />}
          {voucher.tipo === "DISCO" && (
            <InfoPill label="Alcohol" value={voucher.es_mix_evento ? "Mix (pulsera)" : (voucher.con_alcohol ? "Con alcohol" : "Sin alcohol")} />
          )}
          {loc.compClean && <InfoPill label="Complejo / Lugar" value={loc.compClean} fullWidth={!loc.ubicText} />}
          {loc.ubicText && <InfoPill label="Ubicación" value={`📍 ${loc.ubicText}`} fullWidth />}
          {voucher.descripcion && (
            <InfoPill label="Descripción" value={voucher.descripcion} fullWidth />
          )}
        </div>

        {loc.mapsHref && (
          <a
            href={loc.mapsHref}
            target="_blank"
            rel="noopener noreferrer"
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 8,
              width: "100%",
              boxSizing: "border-box",
              padding: "10px 14px",
              borderRadius: 12,
              background: "rgba(56,189,248,0.14)",
              border: "1px solid rgba(56,189,248,0.38)",
              color: "#7dd3fc",
              fontWeight: 700,
              fontSize: "0.85rem",
              textDecoration: "none",
            }}
          >
            <span>📍</span>
            <span>Abrir ubicación en Google Maps ↗</span>
          </a>
        )}

        {Array.isArray(voucher.grupos_detalle) && voucher.grupos_detalle.length > 1 && (
          <div style={{
            width: "100%",
            background: "rgba(255,255,255,0.03)",
            border: "1px solid rgba(255,255,255,0.08)",
            borderRadius: 12,
            padding: "8px 10px",
            display: "flex",
            flexDirection: "column",
            gap: 6,
          }}>
            <div style={{ color: "#94a3b8", fontSize: "0.65rem", textTransform: "uppercase", letterSpacing: "0.05em", fontWeight: 700 }}>
              Detalle por grupo
            </div>
            {voucher.grupos_detalle.map((g, idx) => (
              <div key={`${g.grupo_id}-${idx}`} style={{ fontSize: "0.78rem", color: "#e2e8f0", lineHeight: 1.3 }}>
                <strong>{g.nombre}</strong>: {g.pax ?? 0} PAX · {g.padres ?? 0} Padres · {g.staff ?? 0} Staff
                {g.comida ? ` · ${g.comida}` : ""}
                {g.es_opcional ? " · Opcional" : ""}
              </div>
            ))}
          </div>
        )}

        {/* Tip */}
        {!voucher.usado && (
          <div style={{
            background: "rgba(250,204,21,0.08)",
            border: "1px solid rgba(250,204,21,0.25)",
            borderRadius: 10, padding: "8px 12px",
            display: "flex", alignItems: "center", gap: 8, width: "100%",
          }}>
            <span style={{ fontSize: "1rem" }}>&#128248;</span>
            <span style={{ color: "#fde68a", fontSize: "0.75rem", lineHeight: 1.3 }}>
              Guard&#225; captura de pantalla como respaldo.
            </span>
          </div>
        )}

        {/* Close */}
        <button onClick={onClose} style={{
          background: "rgba(255,255,255,0.06)",
          border: "1px solid rgba(255,255,255,0.12)",
          borderRadius: 999, color: "#94a3b8",
          padding: "10px 32px", fontSize: "0.85rem", fontWeight: 600,
          cursor: "pointer", width: "100%", letterSpacing: "0.02em",
          marginTop: 4
        }}>
          Cerrar
        </button>
      </div>
    </div>
  );
}

function ComidaCard({ comida, onClick }) {
  const meta = getComidaMeta(comida.tipo_comida);
  const usado = comida.usado;
  const loc = getLocationInfo({
    ubicacion: comida.ubicacion,
    mapsUrl: comida.maps_url,
  });
  return (
    <button onClick={onClick} style={{
      width: "100%",
      background: usado
        ? "rgba(15,23,42,0.4)"
        : "linear-gradient(135deg, rgba(15,23,42,0.85) 0%, rgba(30,41,59,0.85) 100%)",
      border: usado ? "1px solid rgba(148,163,184,0.12)" : "1px solid " + meta.color + "30",
      borderRadius: 20, padding: "20px",
      cursor: usado ? "default" : "pointer",
      textAlign: "left",
      display: "flex", alignItems: "center", gap: 16,
      backdropFilter: "blur(12px)", WebkitBackdropFilter: "blur(12px)",
      boxShadow: usado ? "none" : "0 4px 24px " + meta.color + "15",
      opacity: usado ? 0.55 : 1,
      WebkitTapHighlightColor: "transparent",
    }}>
      <div style={{
        width: 52, height: 52, borderRadius: 16,
        background: meta.bg, border: "1px solid " + meta.color + "40",
        display: "flex", alignItems: "center", justifyContent: "center",
        fontSize: "1.6rem", flexShrink: 0,
      }}>
        {meta.emoji}
      </div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{
          color: usado ? "#64748b" : "white", fontWeight: 700, fontSize: "1rem",
          whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", marginBottom: 3,
        }}>
          {(comida.tipo_comida || "").charAt(0).toUpperCase() + (comida.tipo_comida || "").slice(1)}
          {comida.lugar && <span style={{ color: meta.color, fontWeight: 500, fontSize: "0.82rem", marginLeft: 6 }}>· {comida.lugar}</span>}
        </div>
        <div style={{ color: "#64748b", fontSize: "0.82rem", marginBottom: 4 }}>
          {formatFecha(comida.fecha)}{comida.hora ? ` · ${comida.hora}` : ""}
        </div>
        {loc.ubicText && (
          <div style={{ color: "#94a3b8", fontSize: "0.78rem", marginBottom: 5 }}>
            📍 {loc.ubicText}
          </div>
        )}
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <Tag color={meta.color}>{comida.empresa ? `${comida.empresa} · ${comida.grupo}` : comida.grupo}</Tag>
          {comida.cant_pax && <Tag color="#94a3b8">{comida.cant_pax} PAX</Tag>}
        </div>
      </div>
      <div style={{ flexShrink: 0 }}>
        {usado ? (
          <span style={{
            background: "rgba(239,68,68,0.12)", border: "1px solid rgba(239,68,68,0.25)",
            color: "#ef4444", borderRadius: 999, padding: "4px 10px",
            fontSize: "0.72rem", fontWeight: 700, letterSpacing: "0.05em",
          }}>USADO</span>
        ) : (
          <div style={{
            width: 36, height: 36, borderRadius: 999,
            background: meta.color + "20", border: "1px solid " + meta.color + "40",
            display: "flex", alignItems: "center", justifyContent: "center",
            color: meta.color, fontSize: "1.2rem",
          }}>&#8250;</div>
        )}
      </div>
    </button>
  );
}

function ComidaModal({ comida, onClose }) {
  const meta = getComidaMeta(comida.tipo_comida);
  const voucherUrl = BASE_URL + "/vouchers/comida/" + comida.comida_id;
  const loc = getLocationInfo({
    ubicacion: comida.ubicacion,
    mapsUrl: comida.maps_url,
    fallbackLugar: comida.lugar,
  });

  useEffect(() => {
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = ""; };
  }, []);

  return (
    <div onClick={onClose} style={{
      position: "fixed", inset: 0,
      background: "rgba(0,0,0,0.92)", backdropFilter: "blur(8px)", WebkitBackdropFilter: "blur(8px)",
      zIndex: 1000, display: "flex", flexDirection: "column",
      alignItems: "center", justifyContent: "center",
      padding: "24px 20px", overflowY: "auto",
    }}>
      <div onClick={(e) => e.stopPropagation()} style={{
        background: "linear-gradient(160deg, #0f172a 0%, #1e293b 100%)",
        border: "1px solid " + meta.color + "40", borderRadius: 24, padding: "20px 16px",
        width: "100%", maxWidth: 380,
        boxShadow: "0 0 60px " + meta.color + "30, 0 32px 64px rgba(0,0,0,0.6)",
        display: "flex", flexDirection: "column", alignItems: "center", gap: 12,
        maxHeight: "95vh", overflowY: "auto",
      }}>
        {/* Badge + title */}
        <div style={{ textAlign: "center", width: "100%" }}>
          <div style={{
            display: "inline-flex", alignItems: "center", gap: 6,
            background: meta.bg, border: "1px solid " + meta.color + "50",
            borderRadius: 999, padding: "4px 12px", marginBottom: 6,
          }}>
            <span style={{ fontSize: "1rem" }}>{meta.emoji}</span>
            <span style={{ color: meta.color, fontWeight: 700, fontSize: "0.8rem", letterSpacing: "0.05em", textTransform: "uppercase" }}>
              {comida.tipo_comida}
            </span>
          </div>
          <h2 style={{ margin: 0, color: "white", fontSize: "1.25rem", fontWeight: 800, lineHeight: 1.1 }}>
            {comida.lugar || "Restaurante"}
          </h2>
          <p style={{ margin: "4px 0 0", color: "#94a3b8", fontSize: "0.82rem" }}>
            {formatFecha(comida.fecha)}{comida.hora ? ` · ${comida.hora}` : ""}
          </p>
        </div>

        {/* Voucher image (PNG del backend) */}
        <div style={{
          background: "white", borderRadius: 16, padding: 8,
          width: "100%", boxShadow: "0 8px 32px rgba(0,0,0,0.4)", flexShrink: 0,
        }}>
          {comida.usado ? (
            <div style={{
              aspectRatio: "2.35", display: "flex", flexDirection: "column",
              alignItems: "center", justifyContent: "center", gap: 12,
              color: "#ef4444", background: "#fef2f2", borderRadius: 12,
            }}>
              <span style={{ fontSize: "3rem" }}>&#x2717;</span>
              <span style={{ fontWeight: 700, fontSize: "1rem" }}>Voucher ya utilizado</span>
              {comida.fecha_uso && (
                <span style={{ fontSize: "0.8rem", color: "#94a3b8" }}>
                  {comida.fecha_uso.slice(0, 16).replace("T", " ")}
                </span>
              )}
            </div>
          ) : (
            <img src={voucherUrl} alt="Voucher Comida" style={{ width: "100%", height: "auto", display: "block", borderRadius: 8 }} />
          )}
        </div>

        {/* Info grid */}
        <div style={{ width: "100%", display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
          <InfoPill label="Empresa" value={comida.empresa || "—"} />
          <InfoPill label="Grupo" value={comida.grupo || "—"} />
          {comida.cant_pax && <InfoPill label="PAX" value={`${comida.cant_pax} personas`} />}
          {comida.lugar && <InfoPill label="Restaurante" value={comida.lugar} />}
          {loc.ubicText && <InfoPill label="Ubicación" value={`📍 ${loc.ubicText}`} fullWidth />}
        </div>

        {loc.mapsHref && (
          <a
            href={loc.mapsHref}
            target="_blank"
            rel="noopener noreferrer"
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 8,
              width: "100%",
              boxSizing: "border-box",
              padding: "10px 14px",
              borderRadius: 12,
              background: "rgba(56,189,248,0.14)",
              border: "1px solid rgba(56,189,248,0.38)",
              color: "#7dd3fc",
              fontWeight: 700,
              fontSize: "0.85rem",
              textDecoration: "none",
            }}
          >
            <span>📍</span>
            <span>Abrir ubicación en Google Maps ↗</span>
          </a>
        )}

        {!comida.usado && (
          <div style={{
            background: "rgba(255,255,255,0.03)", border: "1px solid rgba(255,255,255,0.08)",
            borderRadius: 12, padding: "10px 14px", width: "100%",
          }}>
            <span style={{ color: "#64748b", fontSize: "0.75rem" }}>
              📲 Presentá este voucher en el restaurante para escanear el QR
            </span>
          </div>
        )}

        <button onClick={onClose} style={{
          background: "rgba(255,255,255,0.06)", border: "1px solid rgba(255,255,255,0.12)",
          borderRadius: 999, color: "#94a3b8", padding: "10px 32px",
          fontSize: "0.85rem", fontWeight: 600, cursor: "pointer", width: "100%",
          letterSpacing: "0.02em", marginTop: 4,
        }}>
          Cerrar
        </button>
      </div>
    </div>
  );
}

function VoucherCard({ voucher, onClick }) {
  const meta = getMeta(voucher.tipo);
  const usado = voucher.usado;
  const loc = getLocationInfo({
    complejo: voucher.complejo,
    ubicacion: voucher.ubicacion,
    mapsUrl: voucher.maps_url,
  });

  return (
    <button onClick={onClick} style={{
      width: "100%",
      background: usado
        ? "rgba(15,23,42,0.4)"
        : "linear-gradient(135deg, rgba(15,23,42,0.85) 0%, rgba(30,41,59,0.85) 100%)",
      border: usado ? "1px solid rgba(148,163,184,0.12)" : "1px solid " + meta.color + "30",
      borderRadius: 20, padding: "20px",
      cursor: usado ? "default" : "pointer",
      textAlign: "left",
      display: "flex", alignItems: "center", gap: 16,
      backdropFilter: "blur(12px)", WebkitBackdropFilter: "blur(12px)",
      boxShadow: usado ? "none" : "0 4px 24px " + meta.color + "15",
      transition: "transform 0.15s ease, box-shadow 0.15s ease",
      opacity: usado ? 0.55 : 1,
      WebkitTapHighlightColor: "transparent",
    }}>
      <div style={{
        width: 52, height: 52, borderRadius: 16,
        background: meta.bg, border: "1px solid " + meta.color + "40",
        display: "flex", alignItems: "center", justifyContent: "center",
        fontSize: "1.6rem", flexShrink: 0,
      }}>
        {meta.emoji}
      </div>

      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{
          color: usado ? "#64748b" : "white",
          fontWeight: 700, fontSize: "1rem",
          whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis",
          marginBottom: 3,
        }}>
          {voucher.evento}
          {voucher.tematica && (
            <span style={{ color: meta.color, fontWeight: 500, fontSize: "0.82rem", marginLeft: 6 }}>
              &middot; {voucher.tematica}
            </span>
          )}
        </div>
        <div style={{ color: "#64748b", fontSize: "0.82rem", marginBottom: 4, textTransform: "capitalize" }}>
          {formatFecha(voucher.fecha)}{voucher.horario ? ` · ${voucher.horario}` : ""}
        </div>
        {loc.displayText && (
          <div style={{ color: "#94a3b8", fontSize: "0.78rem", marginBottom: 5 }}>
            📍 {loc.displayText}
          </div>
        )}
        {voucher.tematica_descripcion && (
          <div style={{
            color: "#94a3b8", fontSize: "0.76rem", marginBottom: 6,
            display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical",
            overflow: "hidden", lineHeight: 1.3
          }}>
            {voucher.tematica_descripcion}
          </div>
        )}
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {voucher.es_padre && (
            <Tag color="#a855f7">🔗 {voucher.grupos_count || voucher.grupos_detalle?.length} grupos</Tag>
          )}
          <Tag color={meta.color}>{voucher.empresa ? `${voucher.empresa} · ${voucher.grupo}` : voucher.grupo}</Tag>
          <Tag color={voucher.es_opcional ? "#ea580c" : "#94a3b8"}>
            {voucher.es_opcional ? "🌟 " : ""}{voucher.estudiantes ?? voucher.pax ?? 0} PAX · {voucher.padres ?? 0} Padres · {voucher.staff ?? 0} Staff
          </Tag>
          {voucher.comida && <Tag color="#94a3b8">{voucher.comida}</Tag>}
        </div>
      </div>

      <div style={{ flexShrink: 0 }}>
        {usado ? (
          <span style={{
            background: "rgba(239,68,68,0.12)", border: "1px solid rgba(239,68,68,0.25)",
            color: "#ef4444", borderRadius: 999, padding: "4px 10px",
            fontSize: "0.72rem", fontWeight: 700, letterSpacing: "0.05em",
          }}>
            USADO
          </span>
        ) : (
          <div style={{
            width: 36, height: 36, borderRadius: 999,
            background: meta.color + "20", border: "1px solid " + meta.color + "40",
            display: "flex", alignItems: "center", justifyContent: "center",
            color: meta.color, fontSize: "1.2rem",
          }}>
            &#8250;
          </div>
        )}
      </div>
    </button>
  );
}

export default function VouchersEmpresa() {
  const { codigo } = useParams();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [errorInfo, setErrorInfo] = useState(null);
  const [selected, setSelected] = useState(null);
  const [selectedComida, setSelectedComida] = useState(null);
  const [countdown, setCountdown] = useState(null);

  const cargar = useCallback(async () => {
    try {
      setLoading(true);
      setErrorInfo(null);
      setCountdown(null);
      const res = await api.get("/vouchers/empresa/" + codigo);
      setData(res.data);
    } catch (err) {
      const status = err.response?.status;
      const detail = err.response?.data?.detail;

      if (!err.response || status === 502 || status === 503 || status === 504) {
        setErrorInfo({
          type: "network",
          title: "Iniciando conexión con el servidor",
          message: "El servidor puede estar despertando tras unos minutos de inactividad o tu conexión móvil tuvo una intermitencia.",
          canRetry: true,
        });
      } else if (status === 404) {
        setErrorInfo({
          type: "notFound",
          title: "Código no encontrado",
          message: typeof detail === "string" ? detail : "El código de acceso no existe o el enlace está incompleto.",
          canRetry: false,
        });
      } else if (status === 403) {
        setErrorInfo({
          type: "forbidden",
          title: "Acceso no disponible",
          message: typeof detail === "string" ? detail : "Este enlace no tiene permisos para ver los vouchers.",
          canRetry: false,
        });
      } else {
        setErrorInfo({
          type: "server",
          title: "Error temporal",
          message: typeof detail === "string" ? detail : "No se pudo cargar la información en este momento.",
          canRetry: true,
        });
      }
    } finally {
      setLoading(false);
    }
  }, [codigo]);

  useEffect(() => { cargar(); }, [cargar]);

  // Auto-reintento cuando es error de red (servidor despertando)
  useEffect(() => {
    if (errorInfo?.type === "network") {
      setCountdown(5);
    } else {
      setCountdown(null);
    }
  }, [errorInfo]);

  useEffect(() => {
    if (countdown === null) return;
    if (countdown <= 0) {
      setCountdown(null);
      cargar();
      return;
    }
    const timer = setTimeout(() => {
      setCountdown((prev) => (prev !== null && prev > 0 ? prev - 1 : null));
    }, 1000);
    return () => clearTimeout(timer);
  }, [countdown, cargar]);

  if (loading) return (
    <div style={fullScreen}>
      <div style={{ textAlign: "center", padding: "0 24px" }}>
        <div style={{
          width: 48, height: 48, borderRadius: "50%",
          border: "3px solid rgba(236,72,153,0.3)",
          borderTopColor: "#ec4899",
          animation: "spin 0.8s linear infinite",
          margin: "0 auto 16px",
        }} />
        <p style={{ color: "#f8fafc", fontSize: "1rem", fontWeight: 600, margin: "0 0 6px" }}>Cargando tus vouchers...</p>
        <p style={{ color: "#64748b", fontSize: "0.82rem", margin: 0 }}>Conectando con el sistema</p>
        <style>{"@keyframes spin { to { transform: rotate(360deg); } }"}</style>
      </div>
    </div>
  );

  if (errorInfo) return (
    <div style={fullScreen}>
      <div style={{ textAlign: "center", padding: "0 24px", maxWidth: 400 }}>
        <div style={{ fontSize: "3.2rem", marginBottom: 16 }}>
          {errorInfo.type === "network" ? "⏳" : errorInfo.type === "notFound" ? "🔍" : "🔒"}
        </div>
        <h2 style={{ color: "white", fontWeight: 800, margin: "0 0 8px", fontSize: "1.35rem" }}>
          {errorInfo.title}
        </h2>
        <p style={{ color: "#94a3b8", fontSize: "0.92rem", lineHeight: 1.5, margin: "0 0 16px" }}>
          {errorInfo.message}
        </p>

        {countdown !== null && (
          <p style={{ color: "#38bdf8", fontSize: "0.85rem", fontWeight: 600, margin: "0 0 16px" }}>
            Reintentando automáticamente en {countdown}s...
          </p>
        )}

        <div style={{ display: "flex", flexDirection: "column", gap: 10, alignItems: "center" }}>
          <button
            onClick={() => cargar()}
            style={{
              background: "linear-gradient(135deg, #ec4899 0%, #a855f7 100%)",
              border: "none",
              borderRadius: 999,
              color: "white",
              padding: "12px 28px",
              fontSize: "0.95rem",
              fontWeight: 700,
              cursor: "pointer",
              boxShadow: "0 4px 16px rgba(236,72,153,0.3)",
              display: "inline-flex",
              alignItems: "center",
              gap: 8,
              transition: "transform 0.15s ease",
            }}
          >
            <span>🔄</span> Reintentar ahora
          </button>

          {codigo && (
            <span style={{ color: "#64748b", fontSize: "0.75rem", marginTop: 8 }}>
              Código ingresado: <code style={{ color: "#cbd5e1" }}>{codigo}</code>
            </span>
          )}
        </div>
      </div>
    </div>
  );

  const vouchers = data?.vouchers || [];
  const comidas = data?.comidas || [];
  const archivadosHistorial = data?.archivados_historial || 0;
  const disponibles = vouchers.filter((v) => !v.usado);
  const usados = vouchers.filter((v) => v.usado);
  const comidasDisponibles = comidas.filter((c) => !c.usado);
  const comidasUsadas = comidas.filter((c) => c.usado);

  return (
    <div style={{
      minHeight: "100vh",
      background: "linear-gradient(160deg, #0a0f1e 0%, #0f172a 50%, #1a0a2e 100%)",
      fontFamily: "'Inter', -apple-system, sans-serif",
      paddingBottom: 40,
    }}>
      <div style={{
        position: "fixed", top: "-15%", right: "-15%",
        width: 400, height: 400, borderRadius: "50%",
        background: "radial-gradient(circle, rgba(168,85,247,0.12) 0%, transparent 70%)",
        pointerEvents: "none",
      }} />
      <div style={{
        position: "fixed", bottom: "-10%", left: "-10%",
        width: 350, height: 350, borderRadius: "50%",
        background: "radial-gradient(circle, rgba(56,189,248,0.08) 0%, transparent 70%)",
        pointerEvents: "none",
      }} />

      {/* Header */}
      <div style={{ padding: "32px 20px 20px", textAlign: "center", position: "relative" }}>
        <div style={{
          display: "inline-flex", alignItems: "center", gap: 8,
          background: "rgba(236,72,153,0.1)", border: "1px solid rgba(236,72,153,0.25)",
          borderRadius: 999, padding: "6px 16px", marginBottom: 14,
        }}>
          <span style={{ fontSize: "0.75rem", color: "#ec4899", fontWeight: 700, letterSpacing: "0.1em", textTransform: "uppercase" }}>
            Cambori&#250; Estudiantil
          </span>
        </div>
        <h1 style={{
          margin: "0 0 6px", color: "white",
          fontSize: "1.8rem", fontWeight: 900, letterSpacing: "-0.02em", lineHeight: 1.1,
        }}>
          {data?.empresa || "Mis Vouchers"}
        </h1>
        {data?.es_personalizado && data?.nombre_link && (
          <div style={{ marginTop: 6 }}>
            <span style={{
              display: "inline-block",
              background: "rgba(168,85,247,0.15)",
              border: "1px solid rgba(168,85,247,0.3)",
              color: "#c084fc",
              fontSize: "0.8rem",
              fontWeight: 600,
              padding: "3px 12px",
              borderRadius: 999,
            }}>
              🔒 Vista Personalizada: {data.nombre_link}
            </span>
          </div>
        )}
        <p style={{ color: "#64748b", margin: 0, fontSize: "0.9rem" }}>
          {disponibles.length} voucher{disponibles.length !== 1 ? "s" : ""} disponible{disponibles.length !== 1 ? "s" : ""}
          {comidasDisponibles.length > 0 && ` · ${comidasDisponibles.length} comida${comidasDisponibles.length !== 1 ? "s" : ""}`}
        </p>
        <div style={{ marginTop: 14 }}>
          <Link
            to={`/control-consumos/${codigo}`}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 8,
              background: "linear-gradient(135deg, rgba(56,189,248,0.15) 0%, rgba(99,102,241,0.15) 100%)",
              border: "1px solid rgba(56,189,248,0.35)",
              borderRadius: 999,
              padding: "8px 18px",
              color: "#38bdf8",
              fontSize: "0.85rem",
              fontWeight: 700,
              textDecoration: "none",
              boxShadow: "0 4px 16px rgba(56,189,248,0.1)",
              transition: "transform 0.15s ease",
            }}
          >
            📋 Ver Acta Formal de Consumos / Vouchers Quemados ›
          </Link>
        </div>
      </div>

      {/* Cards */}
      <div style={{ padding: "0 16px", maxWidth: 480, margin: "0 auto" }}>
        {vouchers.length === 0 && comidas.length === 0 ? (
          <div style={{ textAlign: "center", padding: "60px 20px", color: "#475569" }}>
            <div style={{ fontSize: "3rem", marginBottom: 16 }}>&#127915;</div>
            {archivadosHistorial > 0 ? (
              <>
                <p style={{ fontSize: "1rem", fontWeight: 600, color: "#94a3b8" }}>
                  No hay vouchers activos o recientes para mostrar.
                </p>
                <p style={{ fontSize: "0.85rem", marginTop: 8, color: "#64748b", lineHeight: 1.5 }}>
                  Ten&#233;s {archivadosHistorial} voucher{archivadosHistorial !== 1 ? "s" : ""} utilizado{archivadosHistorial !== 1 ? "s" : ""} de fechas anteriores (m&#225;s de 2 d&#237;as) guardado{archivadosHistorial !== 1 ? "s" : ""} en el historial.
                </p>
                <Link
                  to={`/control-consumos/${codigo}`}
                  style={{
                    display: "inline-block",
                    marginTop: 14,
                    background: "#38bdf8",
                    color: "#0f172a",
                    fontWeight: 700,
                    fontSize: "0.82rem",
                    padding: "8px 18px",
                    borderRadius: 999,
                    textDecoration: "none",
                  }}
                >
                  Ver Historial / Acta Formal
                </Link>
              </>
            ) : (
              <>
                <p style={{ fontSize: "1rem", fontWeight: 600, color: "#64748b" }}>
                  No ten&#233;s vouchers disponibles a&#250;n.
                </p>
                <p style={{ fontSize: "0.85rem", marginTop: 8 }}>
                  Contact&#225; a tu coordinador para m&#225;s informaci&#243;n.
                </p>
              </>
            )}
          </div>
        ) : (
          <>
            {disponibles.length > 0 && (
              <section style={{ marginBottom: 28 }}>
                <SectionLabel text="Disponibles" count={disponibles.length} color="#22c55e" />
                <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                  {disponibles.map((v) => (
                    <VoucherCard key={v.voucher_id} voucher={v} onClick={() => setSelected(v)} />
                  ))}
                </div>
              </section>
            )}
            {usados.length > 0 && (
              <section>
                <SectionLabel text="Ya utilizados" count={usados.length} color="#64748b" />
                <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                  {usados.map((v) => (
                    <VoucherCard key={v.voucher_id} voucher={v} onClick={() => setSelected(v)} />
                  ))}
                </div>
                <div style={{
                  marginTop: 14,
                  padding: "12px 16px",
                  borderRadius: 14,
                  background: "rgba(15,23,42,0.6)",
                  border: "1px solid rgba(148,163,184,0.15)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 12,
                  flexWrap: "wrap"
                }}>
                  <div style={{ fontSize: "0.8rem", color: "#94a3b8" }}>
                    ¿Necesitás el reporte formal de consumos con horario exacto?
                  </div>
                  <Link
                    to={`/control-consumos/${codigo}`}
                    style={{
                      background: "#38bdf8",
                      color: "#0f172a",
                      fontWeight: 700,
                      fontSize: "0.75rem",
                      padding: "6px 14px",
                      borderRadius: 8,
                      textDecoration: "none",
                      whiteSpace: "nowrap"
                    }}
                  >
                    Ver Acta Formal
                  </Link>
                </div>
              </section>
            )}
            {comidas.length > 0 && (
              <>
                <div style={{ height: 1, background: "rgba(255,255,255,0.06)", margin: "20px 0 24px" }} />
                <p style={{ textAlign: "center", color: "#6366f1", fontWeight: 700, fontSize: "0.78rem", letterSpacing: "0.1em", textTransform: "uppercase", marginBottom: 16 }}>
                  🍽️ Vouchers de Comidas en Restaurante
                </p>
                {comidasDisponibles.length > 0 && (
                  <section style={{ marginBottom: 20 }}>
                    <SectionLabel text="Comidas disponibles" count={comidasDisponibles.length} color="#16a34a" />
                    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                      {comidasDisponibles.map((c) => (
                        <ComidaCard key={c.comida_id} comida={c} onClick={() => setSelectedComida(c)} />
                      ))}
                    </div>
                  </section>
                )}
                {comidasUsadas.length > 0 && (
                  <section>
                    <SectionLabel text="Comidas ya utilizadas" count={comidasUsadas.length} color="#64748b" />
                    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                      {comidasUsadas.map((c) => (
                        <ComidaCard key={c.comida_id} comida={c} onClick={() => setSelectedComida(c)} />
                      ))}
                    </div>
                  </section>
                )}
              </>
            )}
            {archivadosHistorial > 0 && (
              <div style={{
                marginTop: 22,
                padding: "12px 16px",
                borderRadius: 14,
                background: "rgba(15,23,42,0.55)",
                border: "1px solid rgba(148,163,184,0.14)",
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 12,
                flexWrap: "wrap",
              }}>
                <div style={{ fontSize: "0.78rem", color: "#94a3b8", lineHeight: 1.4 }}>
                  📁 {archivadosHistorial} voucher{archivadosHistorial !== 1 ? "s" : ""} utilizado{archivadosHistorial !== 1 ? "s" : ""} de hace m&#225;s de 2 d&#237;as guardado{archivadosHistorial !== 1 ? "s" : ""} en el historial.
                </div>
                <Link
                  to={`/control-consumos/${codigo}`}
                  style={{
                    color: "#38bdf8",
                    fontWeight: 700,
                    fontSize: "0.78rem",
                    textDecoration: "none",
                    whiteSpace: "nowrap",
                  }}
                >
                  Ver historial ›
                </Link>
              </div>
            )}
          </>
        )}
        <p style={{ textAlign: "center", color: "#334155", fontSize: "0.75rem", marginTop: 36 }}>
          &#169; 2026 Cambori&#250; Estudiantil
        </p>
      </div>

      {selected && <QRModal voucher={selected} onClose={() => setSelected(null)} />}
      {selectedComida && <ComidaModal comida={selectedComida} onClose={() => setSelectedComida(null)} />}
    </div>
  );
}

const fullScreen = {
  minHeight: "100vh",
  background: "linear-gradient(160deg, #0a0f1e 0%, #0f172a 100%)",
  display: "flex", alignItems: "center", justifyContent: "center",
  fontFamily: "'Inter', -apple-system, sans-serif",
};
