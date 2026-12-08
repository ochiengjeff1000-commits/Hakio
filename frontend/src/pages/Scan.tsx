import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Alert, Button, PageHeader } from "../components/ui";
import { useT } from "../i18n";

const CODE = /HKO-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}/i;

// BarcodeDetector is built into Chrome/Edge/Android and recent Safari; elsewhere we fall back to typing the ID.
declare global { interface Window { BarcodeDetector?: new (o?: { formats: string[] }) => { detect: (v: HTMLVideoElement) => Promise<{ rawValue: string }[]> } } }

/** Pull a HAKIO ID out of whatever a QR code contained (a full URL or the bare ID). */
export const extractHakioId = (raw: string): string | null => (raw.match(CODE)?.[0] ?? null)?.toUpperCase() ?? null;

export default function Scan() {
  const t = useT();
  const nav = useNavigate();
  const video = useRef<HTMLVideoElement>(null);
  const [state, setState] = useState<"idle" | "scanning" | "unsupported" | "denied" | "error">("idle");
  const [seen, setSeen] = useState("");
  const stream = useRef<MediaStream | null>(null);
  const supported = typeof window !== "undefined" && !!window.BarcodeDetector && !!navigator.mediaDevices?.getUserMedia;

  const stop = () => { stream.current?.getTracks().forEach((tr) => tr.stop()); stream.current = null; };
  useEffect(() => stop, []);

  async function start() {
    if (!supported) return setState("unsupported");
    try {
      stream.current = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      if (video.current) { video.current.srcObject = stream.current; await video.current.play(); }
      setState("scanning");
      const det = new window.BarcodeDetector!({ formats: ["qr_code"] });
      const tick = async () => {
        if (!stream.current || !video.current) return;
        try {
          const found = await det.detect(video.current);
          const id = found.map((f) => extractHakioId(f.rawValue)).find(Boolean);
          if (id) { stop(); nav(`/p/${id}`); return; }
          if (found.length) setSeen(t("That QR code isn't a HAKIO passport."));
        } catch { /* keep scanning */ }
        setTimeout(tick, 300);
      };
      tick();
    } catch (e) { stop(); setState((e as DOMException)?.name === "NotAllowedError" ? "denied" : "error"); }
  }

  return (
    <div className="mx-auto max-w-xl px-4 py-10">
      <PageHeader title={t("Scan a QR code")}>{t("Point your camera at the QR code on a HAKIO passport. Your camera image never leaves your phone.")}</PageHeader>
      <div className="overflow-hidden rounded-xl border border-line bg-black"><video ref={video} muted playsInline className="aspect-square w-full object-cover" aria-label={t("Camera preview")} /></div>
      <div className="mt-4 space-y-3">
        {state === "unsupported" && <Alert kind="warning">{t("This browser can't scan QR codes. Use your phone's camera app, or type the HAKIO ID instead.")}</Alert>}
        {state === "denied" && <Alert kind="warning">{t("Camera access was blocked. Allow it in your browser settings, or type the HAKIO ID instead.")}</Alert>}
        {state === "error" && <Alert kind="error">{t("We couldn't start the camera.")}</Alert>}
        {seen && <Alert kind="info">{seen}</Alert>}
        {state !== "scanning" ? <Button onClick={start} full>{t("Start scanning")}</Button> : <Button variant="secondary" full onClick={() => { stop(); setState("idle"); }}>{t("Stop")}</Button>}
        <p className="text-center text-sm"><Link to="/check" className="font-semibold text-hakio-blue-dark underline">{t("Type the HAKIO ID instead")}</Link></p>
      </div>
    </div>
  );
}
