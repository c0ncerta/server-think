interface SparklineProps {
    data: number[];
    width?: number;
    height?: number;
    color?: string;
    gradientId?: string;
    className?: string;
}

export function Sparkline({
    data,
    width = 80,
    height = 24,
    color = "#22c55e",
    gradientId = "sparkGrad",
    className = "",
}: SparklineProps) {
    if (data.length < 2) return null;

    const min = Math.min(...data);
    const max = Math.max(...data);
    const range = max - min || 1;
    const pad = 2;

    const points = data.map((v, i) => {
        const x = pad + (i / (data.length - 1)) * (width - pad * 2);
        const y = height - pad - ((v - min) / range) * (height - pad * 2);
        return `${x},${y}`;
    });

    const polyline = points.join(" ");
    const areaPoints = `${pad},${height - pad} ${polyline} ${width - pad},${height - pad}`;

    const lastValue = data[data.length - 1];
    const prevValue = data[data.length - 2];
    const trend = lastValue >= prevValue ? color : "#ef4444";

    return (
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} className={className}>
            <defs>
                <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={trend} stopOpacity="0.3" />
                    <stop offset="100%" stopColor={trend} stopOpacity="0" />
                </linearGradient>
            </defs>
            <polygon points={areaPoints} fill={`url(#${gradientId})`} />
            <polyline
                points={polyline}
                fill="none"
                stroke={trend}
                strokeWidth="1.5"
                strokeLinecap="round"
                strokeLinejoin="round"
            />
            {/* Last point dot */}
            <circle
                cx={pad + ((data.length - 1) / (data.length - 1)) * (width - pad * 2)}
                cy={height - pad - ((lastValue - min) / range) * (height - pad * 2)}
                r="2"
                fill={trend}
            />
        </svg>
    );
}
