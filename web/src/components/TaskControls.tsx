import type {RobotSummary} from '../types';

type Props = {
  selected: RobotSummary | null;
  destinations: string[];
  destination: string;
  setDestination: (value: string) => void;
  onNavigate: () => void;
  isSubmitting: boolean;
  error: string | null;
};

export function TaskControls({
  selected,
  destinations,
  destination,
  setDestination,
  onNavigate,
  isSubmitting,
  error,
}: Props) {
  return (
    <section className="card task-controls">
      <h2>Task Controls</h2>
      <label>
        Destination
        <select
          value={destination}
          onChange={(event) => setDestination(event.target.value)}
        >
          {destinations.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </label>
      <button disabled={!selected || isSubmitting} onClick={onNavigate}>
        {isSubmitting ? 'Sending...' : 'Send Navigate Order'}
      </button>
      <p className="muted">
        Target robot: {selected ? selected.serialNumber : 'select a robot first'}
      </p>
      {error ? <p className="error">{error}</p> : null}
    </section>
  );
}
