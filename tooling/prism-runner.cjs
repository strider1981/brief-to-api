// Exit if the owning Python process disappears, including an ungraceful exit.
// The parent keeps this pipe open for the lifetime of the mock.
process.stdin.resume();
process.stdin.on('end', () => process.exit(0));
require('../node_modules/@stoplight/prism-cli/dist/index.js');
