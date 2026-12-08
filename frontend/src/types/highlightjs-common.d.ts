// highlight.js ships runtime code for lib/common (the ~40 most used languages)
// but no type entry in its exports map - reuse the main package types.
declare module 'highlight.js/lib/common' {
  import hljs from 'highlight.js';
  export default hljs;
}
