// @vitest-environment node
import { createServer } from "node:net";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  type DevPort,
  ensureDevPortsAvailable,
  getViteAddress,
  parseLsofOwners,
  portIsAvailable,
} from "./dev-ports";

const ports: DevPort[] = [
  { name: "FastAPI", host: "127.0.0.1", port: 8000 },
  { name: "Vite", host: "127.0.0.1", port: 5173 },
];
const owner = { pid: 123456, command: "python3.13", address: "127.0.0.1:8000" };

function dependencies() {
  return {
    available: vi.fn(async () => false),
    findOwners: vi.fn(async () => [owner]),
    confirm: vi.fn(async () => true),
    log: vi.fn(),
    terminate: vi.fn(),
    wait: vi.fn(async () => {}),
    attempts: 1,
  };
}

afterEach(() => vi.restoreAllMocks());

describe("dev port configuration", () => {
  it("matches the default, configured, and overridden Vite addresses", () => {
    expect(getViteAddress([])).toEqual({ host: "127.0.0.1", port: 5173 });
    expect(getViteAddress([], 4173).port).toBe(4173);
    expect(getViteAddress(["--port", "4173", "--port=4174"]).port).toBe(4174);
    expect(getViteAddress(["--host"])).toEqual({ host: "0.0.0.0", port: 5173 });
    expect(getViteAddress(["--host", "localhost", "--port", "0"])).toEqual({
      host: "localhost",
      port: 0,
    });
    expect(getViteAddress(["--host=::1"]).host).toBe("::1");
    for (const args of [["--port"], ["--port=-1"], ["--port=65536"], ["--port=abc"]]) {
      expect(() => getViteAddress(args)).toThrow("Invalid Vite port");
    }
  });

  it("parses multiple listening sockets without confusing file descriptors with PIDs", () => {
    expect(
      parseLsofOwners(
        "p123\ncnode\nf9\nn127.0.0.1:5173\nf10\nn[::1]:5173\np456\ncbun\nf8\nn*:5173\n",
      ),
    ).toEqual([
      { pid: 123, command: "node", address: "127.0.0.1:5173" },
      { pid: 123, command: "node", address: "[::1]:5173" },
      { pid: 456, command: "bun", address: "*:5173" },
    ]);
  });

  it("detects a real occupied port and releases its availability probe", async () => {
    const server = createServer();
    await new Promise<void>((resolve, reject) => {
      server.once("error", reject);
      server.listen(0, "127.0.0.1", resolve);
    });
    const address = server.address();
    if (!address || typeof address === "string") throw new Error("Expected TCP listener");
    const target = { ...ports[0], port: address.port };
    try {
      expect(await portIsAvailable(target)).toBe(false);
    } finally {
      await new Promise<void>((resolve, reject) => {
        server.close((error) => (error ? reject(error) : resolve()));
      });
    }
    expect(await portIsAvailable(target)).toBe(true);
    expect(await portIsAvailable(target)).toBe(true);
  });
});

describe("dev port conflict recovery", () => {
  it("rejects conflicting service ports before starting or stopping any processes", async () => {
    const deps = dependencies();
    await expect(
      ensureDevPortsAvailable([ports[0], { ...ports[1], port: 8000 }], deps),
    ).rejects.toThrow("different ports");
    expect(deps.available).not.toHaveBeenCalled();
    expect(deps.terminate).not.toHaveBeenCalled();
  });

  it("starts without a prompt when all ports are free", async () => {
    const deps = dependencies();
    deps.available.mockResolvedValue(true);
    await ensureDevPortsAvailable(ports, deps);
    expect(deps.confirm).not.toHaveBeenCalled();
    expect(deps.terminate).not.toHaveBeenCalled();
  });

  it("lists both blockers before prompting, then stops each PID once and waits for release", async () => {
    const deps = dependencies();
    const other = { pid: 234567, command: "node", address: "127.0.0.1:5173" };
    deps.findOwners.mockImplementation(async (target?: DevPort) =>
      target?.port === 5173 ? [other, other] : [owner],
    );
    deps.confirm.mockImplementation(async () => {
      expect(deps.log.mock.calls.flat().join("\n")).toContain("PID 123456  python3.13");
      expect(deps.log.mock.calls.flat().join("\n")).toContain("Port 5173 (Vite)");
      return true;
    });
    deps.available.mockImplementation(async () => deps.terminate.mock.calls.length === 2);
    await ensureDevPortsAvailable(ports, deps);
    expect(deps.confirm).toHaveBeenCalledTimes(1);
    expect(deps.terminate.mock.calls).toEqual([[owner.pid], [other.pid]]);
  });

  it("leaves processes alone when the user declines", async () => {
    const deps = dependencies();
    deps.confirm.mockResolvedValue(false);
    await expect(ensureDevPortsAvailable(ports, deps)).rejects.toThrow("Startup cancelled");
    expect(deps.terminate).not.toHaveBeenCalled();
  });

  it("does not stop processes when confirmation is unavailable", async () => {
    const deps = dependencies();
    deps.confirm.mockRejectedValue(new Error("Interactive terminal required"));
    await expect(ensureDevPortsAvailable(ports, deps)).rejects.toThrow("Interactive terminal");
    expect(deps.terminate).not.toHaveBeenCalled();
  });

  it("refuses to kill an unidentified blocker", async () => {
    const deps = dependencies();
    deps.findOwners.mockResolvedValue([]);
    await expect(ensureDevPortsAvailable(ports, deps)).rejects.toThrow("Cannot identify");
    expect(deps.confirm).not.toHaveBeenCalled();
    expect(deps.terminate).not.toHaveBeenCalled();
  });

  it("continues when a blocker exits before inspection finishes", async () => {
    const deps = dependencies();
    deps.findOwners.mockResolvedValue([]);
    deps.available.mockResolvedValueOnce(false).mockResolvedValue(true);
    await ensureDevPortsAvailable(ports, deps);
    expect(deps.confirm).not.toHaveBeenCalled();
  });

  it("refuses to kill a replacement process that was not shown in the prompt", async () => {
    const deps = dependencies();
    deps.findOwners.mockResolvedValueOnce([owner]).mockResolvedValue([{ ...owner, pid: 345678 }]);
    await expect(ensureDevPortsAvailable([ports[0]], deps)).rejects.toThrow("owner of port");
    expect(deps.terminate).not.toHaveBeenCalled();
  });

  it("handles a listener exiting just before the termination signal", async () => {
    const deps = dependencies();
    deps.terminate.mockImplementation(() => {
      throw Object.assign(new Error("Gone"), { code: "ESRCH" });
    });
    deps.available.mockResolvedValueOnce(false).mockResolvedValue(true);
    await ensureDevPortsAvailable([ports[0]], deps);
  });

  it("reports permission errors and never launches over a stubborn blocker", async () => {
    const deps = dependencies();
    deps.terminate.mockImplementationOnce(() => {
      throw Object.assign(new Error("Permission denied"), { code: "EPERM" });
    });
    await expect(ensureDevPortsAvailable([ports[0]], deps)).rejects.toThrow("Permission denied");
    await expect(ensureDevPortsAvailable([ports[0]], deps)).rejects.toThrow("still in use");
    expect(deps.wait).toHaveBeenCalledTimes(1);
  });
});
