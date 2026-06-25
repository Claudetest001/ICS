import type {RobotSummary} from '../types';

type Props = {
  robot: RobotSummary | null;
};

export function RobotPanel({robot}: Props) {
  if (!robot) {
    return (
      <section className="card">
        <h2>Robot</h2>
        <p className="muted">Select a robot on the map.</p>
      </section>
    );
  }

  return (
    <section className="card robot-panel">
      <div className="section-heading">
        <h2>{robot.serialNumber}</h2>
        <span className={`pill pill-${robot.type}`}>{robot.type}</span>
      </div>
      <dl className="robot-detail">
        <dt>Identity</dt>
        <dd>{robot.identity}</dd>
        <dt>Order</dt>
        <dd>{robot.orderId || 'idle'}</dd>
        <dt>Last Node</dt>
        <dd>{robot.lastNodeId || 'unknown'}</dd>
        <dt>Pose</dt>
        <dd>
          {robot.position.x.toFixed(2)}, {robot.position.y.toFixed(2)},{' '}
          {robot.position.theta.toFixed(2)}
        </dd>
        <dt>Map</dt>
        <dd>{robot.position.mapId}</dd>
      </dl>
      <h3>Raw VDA State</h3>
      <pre>{JSON.stringify(robot.raw, null, 2)}</pre>
    </section>
  );
}
