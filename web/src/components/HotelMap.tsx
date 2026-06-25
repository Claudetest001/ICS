import type {HotelMap as HotelMapType, RobotSummary} from '../types';

type Props = {
  map: HotelMapType | null;
  robots: RobotSummary[];
  selectedSerial: string | null;
  onSelect: (robot: RobotSummary) => void;
};

const SCALE = 52;
const HEADING_DEGREES_PER_RADIAN = 180 / Math.PI;

export function HotelMap({map, robots, selectedSerial, onSelect}: Props) {
  if (!map) {
    return (
      <section className="card map-card">
        <h2>Hotel Map</h2>
        <p className="muted">Loading map geometry...</p>
      </section>
    );
  }

  return (
    <section className="card map-card">
      <div className="section-heading">
        <h2>Hotel Map</h2>
        <span>{map.mapId}</span>
      </div>
      <svg
        viewBox={`0 0 ${map.width * SCALE} ${map.height * SCALE}`}
        role="img"
        aria-label="hotel map"
      >
        {Object.entries(map.zones).map(([key, zone]) => (
          <g key={key}>
            <rect
              className={`zone zone-${key}`}
              x={zone.x * SCALE}
              y={(map.height - zone.y - zone.height) * SCALE}
              width={zone.width * SCALE}
              height={zone.height * SCALE}
              rx="10"
            />
            <text
              className="zone-label"
              x={(zone.x + 0.2) * SCALE}
              y={(map.height - zone.y - zone.height + 0.45) * SCALE}
            >
              {zone.label}
            </text>
          </g>
        ))}
        {robots.map((robot) => {
          const x = robot.position.x * SCALE;
          const y = (map.height - robot.position.y) * SCALE;
          const selected = robot.serialNumber === selectedSerial;
          const heading = robot.position.theta * HEADING_DEGREES_PER_RADIAN;

          return (
            <g
              key={robot.serialNumber}
              className={`robot robot-${robot.type} ${
                selected ? 'selected' : ''
              }`}
              transform={`translate(${x} ${y})`}
              onClick={() => onSelect(robot)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  onSelect(robot);
                }
              }}
              role="button"
              tabIndex={0}
              aria-label={`Select ${robot.serialNumber}`}
            >
              <circle r={selected ? 15 : 12} fill={robot.color} />
              <path
                className="robot-heading"
                d="M 0 -20 L 7 -6 L -7 -6 Z"
                transform={`rotate(${heading})`}
              />
              <text className="robot-label" x="18" y="4">
                {robot.serialNumber}
              </text>
            </g>
          );
        })}
      </svg>
    </section>
  );
}
