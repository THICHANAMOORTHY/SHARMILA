import React from "react";
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { BatteryIllustration } from "@/components/battery/BatteryIllustration";
import { EmptyState, ErrorState, ProvenanceTag } from "@/components/ui/Primitives";

describe("BatteryChain AI UI Components", () => {
  it("renders BatteryIllustration with pack code and SOC", () => {
    render(
      <BatteryIllustration
        batteryCode="BAT-2026-0001"
        socPercent={82}
        voltageV={7.74}
        currentA={0.85}
        temperatureC={31.2}
        motorStatus="running"
        dataSource="simulator"
      />
    );
    expect(screen.getByText("BAT-2026-0001")).toBeInTheDocument();
    expect(screen.getByText("82%")).toBeInTheDocument();
    expect(screen.getByText("7.74 V")).toBeInTheDocument();
    expect(screen.getByText("Simulator")).toBeInTheDocument();
  });

  it("renders distinct provenance tags", () => {
    render(
      <div>
        <ProvenanceTag kind="measured" />
        <ProvenanceTag kind="calculated" />
        <ProvenanceTag kind="predicted" />
        <ProvenanceTag kind="simulated" />
      </div>
    );
    expect(screen.getByText("Measured")).toBeInTheDocument();
    expect(screen.getByText("Calculated")).toBeInTheDocument();
    expect(screen.getByText("Predicted (ML)")).toBeInTheDocument();
    expect(screen.getByText("Simulated")).toBeInTheDocument();
  });

  it("renders EmptyState and ErrorState cleanly", () => {
    render(
      <ThemeProvider>
        <MemoryRouter>
          <EmptyState title="No Data" description="Empty description" />
          <ErrorState message="Backend offline" />
        </MemoryRouter>
      </ThemeProvider>
    );
    expect(screen.getByText("No Data")).toBeInTheDocument();
    expect(screen.getByText("Backend offline")).toBeInTheDocument();
  });
});
