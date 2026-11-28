import {defineConfig,loadEnv} from 'vite';
import {fileURLToPath} from 'node:url';

export default defineConfig(({command,mode})=>{
 const env={...loadEnv('dev',process.cwd(),'VITE_'),...loadEnv(mode,process.cwd(),'VITE_')};
 const apiProxy={
  '/__identity':{
   target:env.VITE_IDENTITY_API_URL,
   changeOrigin:true,
   rewrite:path=>path.replace(/^\/__identity/,'')
  },
  '/__inventory':{
   target:env.VITE_INVENTORY_API_URL,
   changeOrigin:true,
   rewrite:path=>path.replace(/^\/__inventory/,'')
  }
 };
 return ({
  resolve:{dedupe:['react','react-dom']},
  server:{
   fs:{allow:[fileURLToPath(new URL('../..',import.meta.url))]},
   ...(command==='serve'&&mode==='dev'?{proxy:apiProxy}: {})
  },
  preview:{proxy:apiProxy}
 });
});
