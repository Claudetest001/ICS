import {useEffect, useMemo, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {fetchHotelMap, fetchRobots, navigateRobot} from './api';
import {HotelMap} from './components/HotelMap';
import {RobotPanel} from './components/RobotPanel';
import {TaskControls} from './components/TaskControls';
import type {HotelMap as HotelMapType, RobotSummary} from './types';
import './styles.css';

const DESTINATIONS = [
  'lobby',
  'front-desk',
  'east-corridor',
  'room-101',
  'room-102',
  'service',
  'elevator',
  'clean-zone',
];

function App() {
  const [map, setMap] = useState<HotelMapType | null>(null);
  const [robots, setRobots] = useState<RobotSummary[]>([]);
  const [selectedSerial, setSelectedSerial] = useState<string | null>(null);
  const [destination, setDestination] = useState(DESTINATIONS[0]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [commandError, setCommandError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const selected = useMemo(
    () => robots.find((robot) => robot.serialNumber === selectedSerial) ?? null,
    [robots, selectedSerial],
  );

  useEffect(() => {
    let active = true;

    fetchHotelMap()
      .then((nextMap) => {
        if (active) {
          setMap(nextMap);
          setLoadError(null);
        }
      })
      .catch((err: Error) => {
        if (active) {
          setLoadError(err.message);
        }
      });

    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;

    async function refreshRobots() {
      try {
        const nextRobots = await fetchRobots();
        if (active) {
          setRobots(nextRobots);
          setLoadError(null);
          if (
            selectedSerial &&
            !nextRobots.some((robot) => robot.serialNumber === selectedSerial)
          ) {
            setSelectedSerial(null);
          }
        }
      } catch (err) {
        if (active) {
          setLoadError((err as Error).message);
        }
      }
    }

    refreshRobots();
    const timer = window.setInterval(refreshRobots, 1000);

    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [selectedSerial]);

  async function sendNavigation() {
    if (!selected) {
      return;
    }

    setIsSubmitting(true);
    try {
      await navigateRobot(selected.serialNumber, destination);
      setCommandError(null);
    } catch (err) {
      setCommandError((err as Error).message);
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <>
      <header>
        <div>
          <h1>ICS Hotel Operations</h1>
          <p>VDA5050 five-robot hotel simulation</p>
        </div>
        <strong>{robots.length} robots online</strong>
      </header>
      {loadError ? <p className="banner error">{loadError}</p> : null}
      <main>
        <HotelMap
          map={map}
          robots={robots}
          selectedSerial={selectedSerial}
          onSelect={(robot) => setSelectedSerial(robot.serialNumber)}
        />
        <aside>
          <TaskControls
            selected={selected}
            destinations={DESTINATIONS}
            destination={destination}
            setDestination={setDestination}
            onNavigate={sendNavigation}
            isSubmitting={isSubmitting}
            error={commandError}
          />
          <RobotPanel robot={selected} />
        </aside>
      </main>
    </>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
