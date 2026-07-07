import { Link } from "react-router-dom"
import { Button } from "@/components/ui/button"
import {
  Camera,
  ScanFace,
  Sparkles,
  Eye,
  Bot,
  FlaskConical,
  ShoppingBag,
  ArrowRight,
  ChevronDown,
} from "lucide-react"

/* ───────────────────────── Navbar ───────────────────────── */

function Navbar() {
  return (
    <nav className="fixed top-0 inset-x-0 z-50 backdrop-blur-lg bg-background/70 border-b border-border/50">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
        <span className="text-base font-semibold tracking-tight">
          SkinAI
        </span>
        <Link to="/chat">
          <Button size="sm">
            Try Agent
            <ArrowRight data-icon="inline-end" className="size-3.5" />
          </Button>
        </Link>
      </div>
    </nav>
  )
}

/* ────────────────── Animated Demo Mockup ────────────────── */

function AnimatedDemo() {
  return (
    <div className="relative mx-auto mt-12 w-full max-w-3xl aspect-[16/10] rounded-2xl border border-border/60 bg-card/80 shadow-2xl overflow-hidden backdrop-blur-sm">
      {/* Subtle grid background */}
      <div className="absolute inset-0 bg-[linear-gradient(rgba(0,0,0,.02)_1px,transparent_1px),linear-gradient(90deg,rgba(0,0,0,.02)_1px,transparent_1px)] bg-[size:24px_24px] dark:bg-[linear-gradient(rgba(255,255,255,.03)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,.03)_1px,transparent_1px)]" />

      {/* ── Step 1: Upload ── */}
      <div className="demo-step demo-step-1 absolute inset-0 flex items-center justify-center p-8">
        <div className="flex flex-col items-center gap-4">
          <div className="flex size-20 items-center justify-center rounded-2xl bg-primary/10 text-primary animate-[demo-bounce_2s_ease-in-out_infinite]">
            <Camera className="size-10" />
          </div>
          <div className="space-y-2 text-center">
            <p className="text-sm font-medium text-foreground">Upload Your Photo</p>
            <div className="mx-auto h-2 w-48 overflow-hidden rounded-full bg-muted">
              <div className="h-full w-full animate-[demo-progress_2.5s_ease-in-out_infinite] rounded-full bg-primary" />
            </div>
          </div>
        </div>
      </div>

      {/* ── Step 2: Analysis ── */}
      <div className="demo-step demo-step-2 absolute inset-0 flex items-center gap-6 p-8">
        {/* Simulated face scan area */}
        <div className="relative flex-1 flex items-center justify-center">
          <div className="size-40 rounded-full bg-gradient-to-br from-primary/20 to-accent/30 flex items-center justify-center">
            <ScanFace className="size-16 text-primary animate-pulse" />
          </div>
          {/* Scan line */}
          <div className="absolute inset-x-8 h-0.5 bg-gradient-to-r from-transparent via-primary to-transparent animate-[demo-scan_2s_ease-in-out_infinite]" />
        </div>
        {/* Analysis results */}
        <div className="flex-1 space-y-3">
          <p className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">Analysis Result</p>
          {[
            { label: "Moisture", value: 72 },
            { label: "Elasticity", value: 65 },
            { label: "Pores", value: 45 },
          ].map((item) => (
            <div key={item.label} className="space-y-1">
              <div className="flex justify-between text-xs">
                <span className="text-muted-foreground">{item.label}</span>
                <span className="font-medium">{item.value}%</span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full rounded-full bg-primary animate-[demo-bar_1.5s_ease-out_forwards]"
                  style={{ width: `${item.value}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* ── Step 3: Recommendations ── */}
      <div className="demo-step demo-step-3 absolute inset-0 flex items-center justify-center gap-4 p-8">
        {[1, 2, 3].map((i) => (
          <div
            key={i}
            className="flex w-36 flex-col items-center gap-2 rounded-xl border border-border bg-card p-4 shadow-md"
            style={{ animationDelay: `${i * 0.2}s` }}
          >
            <div className="flex size-12 items-center justify-center rounded-lg bg-primary/10">
              <ShoppingBag className="size-6 text-primary" />
            </div>
            <div className="h-2 w-20 rounded bg-muted" />
            <div className="h-2 w-16 rounded bg-muted/60" />
            <div className="mt-1 rounded-full bg-primary/15 px-3 py-0.5 text-[10px] font-medium text-primary">
              Score {95 - i * 3}
            </div>
          </div>
        ))}
      </div>

      {/* Step indicator dots */}
      <div className="absolute bottom-4 inset-x-0 flex items-center justify-center gap-2">
        <div className="demo-dot demo-dot-1 size-2 rounded-full bg-primary" />
        <div className="demo-dot demo-dot-2 size-2 rounded-full bg-muted" />
        <div className="demo-dot demo-dot-3 size-2 rounded-full bg-muted" />
      </div>
    </div>
  )
}

/* ──────────────────── Hero Section ──────────────────── */

function HeroSection() {
  return (
    <section className="relative flex min-h-screen flex-col items-center justify-center px-4 pt-14 sm:px-6">
      {/* Gradient blobs */}
      <div className="pointer-events-none absolute -top-40 left-1/2 -translate-x-1/2 size-[600px] rounded-full bg-primary/5 blur-3xl" />
      <div className="pointer-events-none absolute top-1/3 right-0 size-[400px] rounded-full bg-primary/3 blur-3xl" />

      <div className="relative z-10 mx-auto max-w-3xl text-center">
        <p className="mb-4 inline-flex items-center gap-1.5 rounded-full border border-border/60 bg-muted/50 px-3 py-1 text-xs font-medium text-muted-foreground backdrop-blur-sm">
          <Sparkles className="size-3" />
          AI-Powered Skin Analysis
        </p>

        <h1 className="text-4xl font-bold tracking-tight sm:text-5xl lg:text-6xl">
          Your Skin, Analyzed.{" "}
          <span className="bg-gradient-to-r from-primary/80 to-primary bg-clip-text text-transparent">
            Perfect Match, Found.
          </span>
        </h1>

        <p className="mx-auto mt-5 max-w-xl text-base text-muted-foreground sm:text-lg">
          Upload a photo. Our multi-agent AI analyzes your skin conditions
          and recommends the best cosmetic products — all in seconds.
        </p>

        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Link to="/chat">
            <Button size="lg" className="h-11 px-6 text-sm">
              Try Agent
              <ArrowRight data-icon="inline-end" className="size-4" />
            </Button>
          </Link>
          <a href="#process">
            <Button variant="outline" size="lg" className="h-11 px-6 text-sm">
              Learn More
              <ChevronDown data-icon="inline-end" className="size-4" />
            </Button>
          </a>
        </div>
      </div>

      <AnimatedDemo />
    </section>
  )
}

/* ────────────────── Process Section ─────────────────── */

const steps = [
  {
    icon: Camera,
    title: "Upload Photo",
    description:
      "Take a selfie or upload an existing photo. Our system accepts any clear facial image.",
  },
  {
    icon: ScanFace,
    title: "AI Skin Analysis",
    description:
      "Our Vision Language Model detects conditions like acne, wrinkles, dark spots, and pigmentation with severity scores.",
  },
  {
    icon: ShoppingBag,
    title: "Get Recommendations",
    description:
      "Receive personalized cosmetic recommendations tailored to your skin type, concerns, and ingredient safety.",
  },
]

function ProcessSection() {
  return (
    <section id="process" className="py-24 px-4 sm:px-6">
      <div className="mx-auto max-w-5xl">
        <div className="text-center">
          <p className="text-sm font-semibold uppercase tracking-wider text-primary">
            How It Works
          </p>
          <h2 className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl">
            Three Simple Steps
          </h2>
          <p className="mx-auto mt-3 max-w-lg text-muted-foreground">
            From photo upload to personalized cosmetic recommendations — our
            AI handles everything automatically.
          </p>
        </div>

        <div className="mt-14 grid gap-8 sm:grid-cols-3">
          {steps.map((step, idx) => (
            <div
              key={step.title}
              className="landing-fade-up group relative rounded-2xl border border-border/50 bg-card/60 p-6 text-center backdrop-blur-sm transition-shadow hover:shadow-lg"
              style={{ animationDelay: `${idx * 150}ms` }}
            >
              {/* Step number */}
              <span className="absolute -top-3 left-1/2 -translate-x-1/2 flex size-6 items-center justify-center rounded-full bg-primary text-[11px] font-bold text-primary-foreground">
                {idx + 1}
              </span>
              <div className="mx-auto mb-4 flex size-14 items-center justify-center rounded-xl bg-primary/10 text-primary transition-colors group-hover:bg-primary/15">
                <step.icon className="size-7" />
              </div>
              <h3 className="text-base font-semibold">{step.title}</h3>
              <p className="mt-2 text-sm text-muted-foreground leading-relaxed">
                {step.description}
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ────────────────── Features Section ────────────────── */

const features = [
  {
    icon: Eye,
    title: "VLM Skin Diagnosis",
    description:
      "State-of-the-art Vision Language Model identifies skin conditions and assigns severity levels from a single photo.",
  },
  {
    icon: Bot,
    title: "Multi-Agent AI System",
    description:
      "Specialized agents collaborate — skin analyst, ingredient checker, and product recommender — for comprehensive results.",
  },
  {
    icon: FlaskConical,
    title: "Ingredient Analysis",
    description:
      "Every recommended product is screened for ingredient safety, allergens, and compatibility with your skin profile.",
  },
  {
    icon: Sparkles,
    title: "Personalized Matching",
    description:
      "AI considers your skin type, concerns, and sensitivity to find cosmetics with the highest compatibility score.",
  },
]

function FeaturesSection() {
  return (
    <section className="border-t border-border/50 bg-muted/30 py-24 px-4 sm:px-6">
      <div className="mx-auto max-w-5xl">
        <div className="text-center">
          <p className="text-sm font-semibold uppercase tracking-wider text-primary">
            Features
          </p>
          <h2 className="mt-2 text-3xl font-bold tracking-tight sm:text-4xl">
            Powered by Advanced AI
          </h2>
          <p className="mx-auto mt-3 max-w-lg text-muted-foreground">
            Cutting-edge technology working together to give you the most
            accurate skin analysis and product recommendations.
          </p>
        </div>

        <div className="mt-14 grid gap-6 sm:grid-cols-2">
          {features.map((feature, idx) => (
            <div
              key={feature.title}
              className="landing-fade-up group flex gap-4 rounded-2xl border border-border/50 bg-card/60 p-5 backdrop-blur-sm transition-shadow hover:shadow-lg"
              style={{ animationDelay: `${idx * 120}ms` }}
            >
              <div className="flex size-11 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary transition-colors group-hover:bg-primary/15">
                <feature.icon className="size-5" />
              </div>
              <div>
                <h3 className="text-sm font-semibold">{feature.title}</h3>
                <p className="mt-1 text-sm text-muted-foreground leading-relaxed">
                  {feature.description}
                </p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ──────────────────── Footer CTA ──────────────────── */

function FooterCta() {
  return (
    <section className="py-20 px-4 sm:px-6 text-center">
      <div className="mx-auto max-w-xl">
        <h2 className="text-2xl font-bold sm:text-3xl">
          Ready to discover your perfect skincare?
        </h2>
        <p className="mt-3 text-muted-foreground">
          Start your free AI skin analysis now — no sign-up required.
        </p>
        <Link to="/chat" className="mt-6 inline-block">
          <Button size="lg" className="h-11 px-8 text-sm">
            Start Diagnosis
            <ArrowRight data-icon="inline-end" className="size-4" />
          </Button>
        </Link>
      </div>
    </section>
  )
}

/* ──────────────────── Landing Page ──────────────────── */

export function LandingPage() {
  return (
    <div className="min-h-screen">
      <Navbar />
      <HeroSection />
      <ProcessSection />
      <FeaturesSection />
      <FooterCta />
    </div>
  )
}
