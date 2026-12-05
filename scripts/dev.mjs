import { spawn } from 'node:child_process';

const processes = [
  ['Legacy app', ['run', 'dev:legacy']],
  ['New applications', ['exec', 'turbo', 'run', 'dev', '--filter=site', '--filter=web', '--parallel']],
];

const children = processes.map(([name, args]) => {
  const child = spawn('pnpm', args, {
    stdio: 'inherit',
    detached: true,
  });

  child.on('error', (error) => {
    console.error(`${name} failed to start:`, error);
    shutdown(1);
  });

  child.on('exit', (code) => {
    if (!shuttingDown) {
      console.error(`${name} stopped unexpectedly (exit code: ${code}).`);
      shutdown(code ?? 1);
    }
  });

  return child;
});

let shuttingDown = false;

function shutdown(exitCode = 0) {
  if (shuttingDown) return;
  shuttingDown = true;

  for (const child of children) {
    if (child.pid) {
      try {
        process.kill(-child.pid, 'SIGTERM');
      } catch {
        // The process may already have exited.
      }
    }
  }

  process.exitCode = exitCode;
}

process.on('SIGINT', () => shutdown());
process.on('SIGTERM', () => shutdown());
