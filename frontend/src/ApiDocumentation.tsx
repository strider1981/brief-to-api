import React from "react";
import SwaggerUI from "swagger-ui-react";
import "swagger-ui-react/swagger-ui.css";
const UI = SwaggerUI as React.ComponentType<
  React.ComponentProps<typeof SwaggerUI> & { validatorUrl: null }
>;
export default function ApiDocumentation({
  spec,
}: {
  spec: Record<string, unknown>;
}) {
  return <UI spec={spec} supportedSubmitMethods={[]} validatorUrl={null} />;
}
