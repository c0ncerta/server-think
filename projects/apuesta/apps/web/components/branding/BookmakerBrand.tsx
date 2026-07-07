import type { BookmakerKey } from "@shared/types";
import { getBookmakerLabel, getBookmakerMeta } from "@/lib/constants";

type BookmakerBrandProps = {
  bookmakerKey?: BookmakerKey | string | null;
  size?: "sm" | "md" | "compact";
  active?: boolean;
  showLabelFallback?: boolean;
  className?: string;
};

const SIZE_CLASSNAMES = {
  sm: {
    wrapper: "gap-1.5",
    label: "text-[11px]",
    logoOnly: {
      stake: "h-4 w-auto max-w-[3.8rem]",
      winamax_es: "h-4 w-auto max-w-[5.4rem]",
      default: "h-4 w-auto max-w-[4rem]",
    },
    icon: "h-4 w-4",
  },
  md: {
    wrapper: "gap-2",
    label: "text-xs",
    logoOnly: {
      stake: "h-[1.15rem] w-auto max-w-[4.8rem]",
      winamax_es: "h-[1.1rem] w-auto max-w-[6.4rem]",
      default: "h-[1.1rem] w-auto max-w-[4.6rem]",
    },
    icon: "h-5 w-5",
  },
  compact: {
    wrapper: "gap-1",
    label: "text-[10px]",
    logoOnly: {
      stake: "h-3.5 w-auto max-w-[2.8rem]",
      winamax_es: "h-3.5 w-auto max-w-[3rem]",
      default: "h-3.5 w-auto max-w-[2.4rem]",
    },
    icon: "h-3.5 w-3.5",
  },
} as const;

function joinClasses(...values: Array<string | false | null | undefined>) {
  return values.filter(Boolean).join(" ");
}

export function BookmakerBrand({
  bookmakerKey,
  size = "sm",
  active = false,
  showLabelFallback = true,
  className,
}: BookmakerBrandProps) {
  const meta = getBookmakerMeta(bookmakerKey);
  const label = getBookmakerLabel(bookmakerKey);
  const tone = active ? "opacity-100" : "opacity-90";
  const sizeClass = SIZE_CLASSNAMES[size];

  if (!meta || !meta.logoSrc) {
    if (!showLabelFallback || !label) return null;
    return (
      <span className={joinClasses("font-semibold text-slate-300", sizeClass.label, className)}>
        {label}
      </span>
    );
  }

  if (meta.renderMode === "logo-only") {
    const logoClass =
      meta.key === "stake"
        ? sizeClass.logoOnly.stake
        : meta.key === "winamax_es"
          ? sizeClass.logoOnly.winamax_es
          : sizeClass.logoOnly.default;

    return (
      <span
        className={joinClasses(
          "inline-flex items-center justify-center",
          tone,
          className,
        )}
      >
        <img
          src={meta.logoSrc}
          alt={meta.label}
          data-bookmaker-logo={meta.key}
          className={joinClasses("object-contain", logoClass)}
        />
      </span>
    );
  }

  if (size === "compact") {
    return (
      <span
        className={joinClasses(
          "inline-flex items-center justify-center",
          tone,
          className,
        )}
      >
        <img
          src={meta.logoSrc}
          alt={meta.label}
          data-bookmaker-logo={meta.key}
          className={joinClasses("object-contain shrink-0", sizeClass.icon)}
        />
      </span>
    );
  }

  return (
    <span
      className={joinClasses(
        "inline-flex items-center text-slate-200",
        sizeClass.wrapper,
        tone,
        className,
      )}
    >
      <img
        src={meta.logoSrc}
        alt={meta.label}
        data-bookmaker-logo={meta.key}
        className={joinClasses("object-contain shrink-0", sizeClass.icon)}
      />
      <span className={joinClasses("font-semibold tracking-tight", sizeClass.label)}>
        {meta.label}
      </span>
    </span>
  );
}
