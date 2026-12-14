# vue

This template should help get you started developing with Vue 3 in Vite.

## Recommended IDE Setup

[VSCode](https://code.visualstudio.com/) + [Volar](https://marketplace.visualstudio.com/items?itemName=Vue.volar) (and disable Vetur) + [TypeScript Vue Plugin (Volar)](https://marketplace.visualstudio.com/items?itemName=Vue.vscode-typescript-vue-plugin).

## Customize configuration

See [Vite Configuration Reference](https://vitejs.dev/config/).

## Project Setup

```sh
npm install
```

## Default roles

Roles are provided by the backend via `/api/userinfo`. Every authenticated user
receives the `Medarbejder` role plus any roles listed in the backend environment
variable `DEFAULT_ROLES` (comma-separated, e.g. `DEFAULT_ROLES=Admin`), in
addition to their Keycloak client roles. Default roles apply to both frontend
routing/UI and backend authorization. Never set `DEFAULT_ROLES=Admin` outside
local development, as it grants every user admin rights.

### Compile and Hot-Reload for Development

```sh
npm run dev
```

### Compile and Minify for Production

```sh
npm run build
```
