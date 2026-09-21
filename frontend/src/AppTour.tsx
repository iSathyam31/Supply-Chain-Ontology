import { useState, useEffect, useRef, useCallback } from "react";
import {
  X,
  ChevronRight,
  ChevronLeft,
  Database,
  BarChart3,
  Activity,
  Sparkles,
  Zap,
  ArrowRight,
} from "lucide-react";

const TOUR_KEY = "supply-chain-ontology.tour-completed";

interface TourStep {
  id: string;
  title: string;
  description: string;
  icon: React.ReactNode;
  target?: string; // CSS selector of the element to spotlight
  position?: "center" | "bottom-left" | "bottom-right" | "top-right";
  accentColor: string;
  badge?: string;
}

const TOUR_STEPS: TourStep[] = [
  {
    id: "welcome",
    title: "Welcome to 3M Ontologist",
    description:
      "Your AI-powered supply chain intelligence platform. We'll give you a quick tour of the three core features so you can get the most out of this tool. It only takes 30 seconds.",
    icon: <Sparkles size={28} />,
    position: "center",
    accentColor: "#38bdf8",
    badge: "👋 Welcome",
  },
  {
    id: "ai-chat",
    title: "AI Chat & Query Builder",
    description:
      "Ask any supply chain question in plain English. Our Snowflake Cortex Agent translates it to SQL, validates safety, estimates cost, and returns rich data — no SQL knowledge needed.",
    icon: <Database size={28} />,
    target: '[data-tour="nav-chat"]',
    position: "bottom-right",
    accentColor: "#38bdf8",
    badge: "01 — AI Chat",
  },
  {
    id: "dashboard",
    title: "Executive KPI Dashboard",
    description:
      "Live operational metrics at a glance — total revenues across Store, Catalog, and Web channels, item counts, store counts, active customers, and more. Powered by real Snowflake data.",
    icon: <BarChart3 size={28} />,
    target: '[data-tour="nav-dashboard"]',
    position: "bottom-right",
    accentColor: "#a78bfa",
    badge: "02 — Dashboard",
  },
  {
    id: "analytics",
    title: "Governed Analytics Engine",
    description:
      "Six canonical TPC-DS metrics computed live against 100 GB+ of data using TABLESAMPLE micro-partition sampling — results in seconds, not minutes. Click any metric to drill into its SQL formula.",
    icon: <Activity size={28} />,
    target: '[data-tour="nav-analytics"]',
    position: "bottom-right",
    accentColor: "#34d399",
    badge: "03 — Analytics",
  },
  {
    id: "done",
    title: "You're all set!",
    description:
      "Start by asking a question in AI Chat, or explore the live dashboard. You can replay this tour anytime from the sidebar. The warehouse is ready.",
    icon: <Zap size={28} />,
    position: "center",
    accentColor: "#34d399",
    badge: "🚀 Let's go!",
  },
];

function useSpotlight(target?: string) {
  const [rect, setRect] = useState<DOMRect | null>(null);

  useEffect(() => {
    if (!target) {
      setRect(null);
      return;
    }
    const el = document.querySelector(target);
    if (!el) { setRect(null); return; }
    const update = () => setRect(el.getBoundingClientRect());
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, [target]);

  return rect;
}

function SpotlightOverlay({ rect }: { rect: DOMRect | null }) {
  if (!rect) return null;
  const pad = 8;
  return (
    <svg
      className="tour-spotlight-svg"
      style={{ position: "fixed", inset: 0, width: "100vw", height: "100vh", pointerEvents: "none", zIndex: 9998 }}
    >
      <defs>
        <mask id="spotlight-mask">
          <rect width="100%" height="100%" fill="white" />
          <rect
            x={rect.left - pad}
            y={rect.top - pad}
            width={rect.width + pad * 2}
            height={rect.height + pad * 2}
            rx="10"
            fill="black"
          />
        </mask>
      </defs>
      <rect
        width="100%"
        height="100%"
        fill="rgba(0,0,0,0.72)"
        mask="url(#spotlight-mask)"
      />
      {/* Glowing ring around target */}
      <rect
        x={rect.left - pad - 1}
        y={rect.top - pad - 1}
        width={rect.width + (pad + 1) * 2}
        height={rect.height + (pad + 1) * 2}
        rx="11"
        fill="none"
        stroke="#38bdf8"
        strokeWidth="1.5"
        opacity="0.7"
      />
    </svg>
  );
}

interface TourCardProps {
  step: TourStep;
  stepIndex: number;
  totalSteps: number;
  onNext: () => void;
  onPrev: () => void;
  onSkip: () => void;
  spotlightRect: DOMRect | null;
}

function TourCard({ step, stepIndex, totalSteps, onNext, onPrev, onSkip, spotlightRect }: TourCardProps) {
  const isFirst = stepIndex === 0;
  const isLast = stepIndex === totalSteps - 1;
  const isCentered = step.position === "center" || !spotlightRect;

  // Position card relative to spotlight rect when available
  let cardStyle: React.CSSProperties = {};
  if (!isCentered && spotlightRect) {
    const cardWidth = 380;
    const cardHeight = 260;
    const margin = 20;

    if (step.position === "bottom-right") {
      let left = spotlightRect.right + margin;
      let top = spotlightRect.top;
      // Clamp to viewport
      if (left + cardWidth > window.innerWidth - 16) left = spotlightRect.left - cardWidth - margin;
      if (top + cardHeight > window.innerHeight - 16) top = window.innerHeight - cardHeight - 16;
      cardStyle = { position: "fixed", left, top };
    } else if (step.position === "bottom-left") {
      let left = spotlightRect.left - cardWidth - margin;
      let top = spotlightRect.top;
      if (left < 16) left = spotlightRect.right + margin;
      if (top + cardHeight > window.innerHeight - 16) top = window.innerHeight - cardHeight - 16;
      cardStyle = { position: "fixed", left, top };
    } else if (step.position === "top-right") {
      let left = spotlightRect.right + margin;
      let top = spotlightRect.bottom - cardHeight;
      if (left + cardWidth > window.innerWidth - 16) left = spotlightRect.left - cardWidth - margin;
      cardStyle = { position: "fixed", left, top };
    }
  }

  return (
    <div
      className={`tour-card ${isCentered ? "tour-card--center" : "tour-card--anchored"}`}
      style={{
        "--tour-accent": step.accentColor,
        ...cardStyle,
      } as React.CSSProperties}
    >
      {/* Header */}
      <div className="tour-card-header">
        <div className="tour-card-icon" style={{ color: step.accentColor }}>
          {step.icon}
        </div>
        <div className="tour-card-badge">{step.badge}</div>
        <button className="tour-card-close" onClick={onSkip} title="Skip tour">
          <X size={15} />
        </button>
      </div>

      {/* Content */}
      <div className="tour-card-body">
        <h3 className="tour-card-title">{step.title}</h3>
        <p className="tour-card-desc">{step.description}</p>
      </div>

      {/* Progress dots */}
      <div className="tour-progress-dots">
        {TOUR_STEPS.map((_, i) => (
          <span
            key={i}
            className={`tour-dot ${i === stepIndex ? "tour-dot--active" : i < stepIndex ? "tour-dot--done" : ""}`}
            style={i === stepIndex ? { background: step.accentColor } : undefined}
          />
        ))}
      </div>

      {/* Footer actions */}
      <div className="tour-card-footer">
        <button className="tour-skip-btn" onClick={onSkip}>
          {isLast ? "Finish" : "Skip tour"}
        </button>
        <div className="tour-nav-btns">
          {!isFirst && (
            <button className="tour-prev-btn" onClick={onPrev}>
              <ChevronLeft size={16} />
              Back
            </button>
          )}
          <button className="tour-next-btn" onClick={onNext} style={{ background: step.accentColor }}>
            {isLast ? (
              <>Start exploring <ArrowRight size={15} /></>
            ) : (
              <>Next <ChevronRight size={16} /></>
            )}
          </button>
        </div>
      </div>

      {/* Accent glow border */}
      <div className="tour-card-glow" style={{ background: step.accentColor }} />
    </div>
  );
}

export function useTour() {
  const [isOpen, setIsOpen] = useState(false);

  useEffect(() => {
    const completed = localStorage.getItem(TOUR_KEY);
    if (!completed) {
      // Short delay so the app finishes rendering first
      const t = setTimeout(() => setIsOpen(true), 600);
      return () => clearTimeout(t);
    }
  }, []);

  const startTour = useCallback(() => setIsOpen(true), []);
  const closeTour = useCallback(() => {
    setIsOpen(false);
    localStorage.setItem(TOUR_KEY, "true");
  }, []);

  return { isOpen, startTour, closeTour };
}

export default function AppTour({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) {
  const [stepIndex, setStepIndex] = useState(0);
  const step = TOUR_STEPS[stepIndex];
  const spotlightRect = useSpotlight(isOpen ? step.target : undefined);

  // Reset to step 0 when re-opened
  useEffect(() => {
    if (isOpen) setStepIndex(0);
  }, [isOpen]);

  const next = useCallback(() => {
    if (stepIndex < TOUR_STEPS.length - 1) setStepIndex((i) => i + 1);
    else onClose();
  }, [stepIndex, onClose]);

  const prev = useCallback(() => {
    if (stepIndex > 0) setStepIndex((i) => i - 1);
  }, [stepIndex]);

  // Keyboard navigation
  useEffect(() => {
    if (!isOpen) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight" || e.key === "Enter") next();
      else if (e.key === "ArrowLeft") prev();
      else if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [isOpen, next, prev, onClose]);

  if (!isOpen) return null;

  const isCentered = step.position === "center" || !step.target || !spotlightRect;

  return (
    <>
      {/* Backdrop — only show full overlay when not using spotlight */}
      {isCentered && <div className="tour-backdrop" onClick={onClose} />}

      {/* Spotlight mask around the target element */}
      {!isCentered && <SpotlightOverlay rect={spotlightRect} />}

      {/* Card */}
      <TourCard
        step={step}
        stepIndex={stepIndex}
        totalSteps={TOUR_STEPS.length}
        onNext={next}
        onPrev={prev}
        onSkip={onClose}
        spotlightRect={isCentered ? null : spotlightRect}
      />
    </>
  );
}
