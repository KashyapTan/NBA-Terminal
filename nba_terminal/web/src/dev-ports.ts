import { execFile } from "node:child_process";
import { lookup } from "node:dns/promises";
import { createServer } from "node:net";
import { setTimeout as delay } from "node:timers/promises";
import { promisify } from "node:util";

const exec = promisify(execFile);

export interface DevPort {
  name: string;
  port: number;
  host: string;
}

export interface PortOwner {
  pid: number;
  command: string;
  address: string;
}

export function getViteAddress(args: string[], defaultPort = 5173) {
  let port = String(defaultPort);
  let host = "127.0.0.1";
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--port") port = args[++i] ?? "";
    else if (args[i].startsWith("--port=")) port = args[i].slice(7);
    else if (args[i] === "--host") {
      host = args[i + 1] && !args[i + 1].startsWith("-") ? args[++i] : "0.0.0.0";
    } else if (args[i].startsWith("--host=")) host = args[i].slice(7) || "0.0.0.0";
  }
  if (!/^\d+$/.test(port) || Number(port) > 65535) {
    throw new Error(`Invalid Vite port: ${port || "(missing value)"}`);
  }
  return { host, port: Number(port) };
}

export async function portIsAvailable({ host, port }: DevPort): Promise<boolean> {
  return new Promise((resolve, reject) => {
    const server = createServer();
    server.once("error", (error: NodeJS.ErrnoException) => {
      if (error.code === "EADDRINUSE") resolve(false);
      else reject(error);
    });
    server.listen({ host, port, exclusive: true }, () => {
      server.close((error) => (error ? reject(error) : resolve(true)));
    });
  });
}

export function parseLsofOwners(output: string): PortOwner[] {
  const owners: PortOwner[] = [];
  let pid = 0;
  let command = "unknown";
  for (const line of output.split(/\r?\n/)) {
    if (line.startsWith("p")) pid = Number(line.slice(1));
    else if (line.startsWith("c")) command = line.slice(1);
    else if (line.startsWith("n") && Number.isSafeInteger(pid) && pid > 0) {
      owners.push({ pid, command, address: line.slice(1) });
    }
  }
  return owners;
}

export async function findPortOwners(target: DevPort): Promise<PortOwner[]> {
  let owners: PortOwner[];
  if (process.platform === "win32") {
    const script = `ConvertTo-Json -Compress -InputObject @(Get-NetTCPConnection -State Listen -LocalPort ${target.port} -ErrorAction SilentlyContinue | ForEach-Object { $proc = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue; [PSCustomObject]@{pid=$_.OwningProcess; command=$proc.ProcessName; address=($_.LocalAddress + ':${target.port}')} })`;
    const { stdout } = await exec("powershell.exe", ["-NoProfile", "-Command", script]);
    owners = stdout.trim() ? JSON.parse(stdout) : [];
  } else {
    try {
      const { stdout } = await exec("lsof", [
        "-nP",
        `-iTCP:${target.port}`,
        "-sTCP:LISTEN",
        "-Fpcn",
      ]);
      owners = parseLsofOwners(stdout);
    } catch (error) {
      const failure = error as { code?: number; stdout?: string; stderr?: string };
      if (failure.code === 1 && !failure.stdout && !failure.stderr) return [];
      throw new Error(
        "Could not inspect port owners. Make sure lsof is installed and accessible.",
        {
          cause: error,
        },
      );
    }
  }

  const { address: host } = await lookup(target.host);
  return owners.filter(({ address }) => {
    const listener = address.slice(0, address.lastIndexOf(":")).replace(/^\[|\]$/g, "");
    return ["0.0.0.0", "::"].includes(host) || ["*", "0.0.0.0", "::", host].includes(listener);
  });
}

export async function ensureDevPortsAvailable(
  ports: DevPort[],
  {
    available = portIsAvailable,
    findOwners = findPortOwners,
    confirm,
    log = console.log,
    terminate = (pid: number) => process.kill(pid, "SIGTERM"),
    wait = () => delay(100),
    attempts = 50,
  }: {
    available?: typeof portIsAvailable;
    findOwners?: typeof findPortOwners;
    confirm: () => Promise<boolean>;
    log?: (message: string) => void;
    terminate?: (pid: number) => void;
    wait?: () => Promise<unknown>;
    attempts?: number;
  },
): Promise<void> {
  const fixedPorts = ports.filter(({ port }) => port !== 0).map(({ port }) => port);
  if (new Set(fixedPorts).size !== fixedPorts.length) {
    throw new Error("FastAPI and Vite need different ports. Choose a Vite port other than 8000.");
  }
  const blocked: { target: DevPort; owners: PortOwner[] }[] = [];
  for (const target of ports) {
    if (await available(target)) continue;
    const owners = await findOwners(target);
    // A previous server may have exited while we were inspecting it.
    if (!owners.length && (await available(target))) continue;
    log(`\nPort ${target.port} (${target.name}) is in use:`);
    for (const owner of owners) {
      log(`  PID ${owner.pid}  ${owner.command}  ${owner.address}`);
    }
    if (!owners.length) {
      throw new Error(
        `Cannot identify the process blocking port ${target.port}; stop it manually.`,
      );
    }
    blocked.push({ target, owners });
  }
  if (!blocked.length) return;
  if (!(await confirm())) {
    throw new Error("Startup cancelled. No blocking processes were stopped.");
  }

  // Only stop listeners the user saw, never an entire process group.
  const approved = new Set(blocked.flatMap(({ owners }) => owners.map(({ pid }) => pid)));
  const current = new Set<number>();
  for (const { target } of blocked) {
    for (const { pid } of await findOwners(target)) {
      if (!approved.has(pid) || pid === process.pid || pid === process.ppid) {
        throw new Error(
          `The owner of port ${target.port} changed or is this launcher; run dev again.`,
        );
      }
      current.add(pid);
    }
  }
  for (const pid of current) {
    log(`Stopping PID ${pid}...`);
    try {
      terminate(pid);
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== "ESRCH") throw error;
    }
  }
  for (let attempt = 0; attempt <= attempts; attempt++) {
    const status = await Promise.all(ports.map(available));
    if (status.every(Boolean)) return;
    if (attempt < attempts) await wait();
  }
  throw new Error(
    "A dev port is still in use after 5 seconds. Stop its process manually and retry.",
  );
}
