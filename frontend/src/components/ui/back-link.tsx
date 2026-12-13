import { ArrowLeft } from "lucide-react";
import { Link } from "react-router";

import { Button } from "./button";

export function BackLink({ to, label }: { to: string; label: string }) {
  return (
    <Button asChild size="sm" variant="outline" className="self-start">
      <Link to={to}>
        <ArrowLeft aria-hidden="true" />
        {label}
      </Link>
    </Button>
  );
}
