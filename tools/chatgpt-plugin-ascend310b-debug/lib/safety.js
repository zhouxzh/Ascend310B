// Use the same read-only grammar as the DSH debug plugin. Keeping two
// allowlists made DSH accept commands (including ROS 2 queries) that this
// MCP entry point still rejected.
export { validateReadOnlyCommand } from './shared/shell.js';
