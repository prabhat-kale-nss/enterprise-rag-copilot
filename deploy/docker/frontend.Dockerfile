FROM nginxinc/nginx-unprivileged:1.27-alpine
COPY deploy/docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY frontend /usr/share/nginx/html
COPY deploy/docker/config.js /usr/share/nginx/html/config.js
EXPOSE 8080