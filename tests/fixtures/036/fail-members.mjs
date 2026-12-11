// Loaded with NODE_OPTIONS=--import to make archify fail on the members page (spec 036, SC-002).
if (process.argv.some((argument) => argument.endsWith('members.archify.md'))) {
  console.error('archify made to fail on the members page');
  process.exit(1);
}
