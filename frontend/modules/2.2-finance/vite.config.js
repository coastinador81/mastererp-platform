import {defineConfig} from 'vite';
import {fileURLToPath} from 'node:url';
import {devApiProxy} from '../../shared/dev-api-proxy.mjs';
export default defineConfig({resolve:{dedupe:['react','react-dom','driver.js'],alias:{jspdf:fileURLToPath(new URL('./node_modules/jspdf/dist/jspdf.es.min.js',import.meta.url))}},server:{fs:{allow:[fileURLToPath(new URL('../..',import.meta.url))]},proxy:devApiProxy()}});
