FROM nginx:1.27-alpine

COPY dist/index.html /usr/share/nginx/html/index.html

EXPOSE 80
