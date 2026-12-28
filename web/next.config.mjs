/** @type {import('next').NextConfig} */
const nextConfig = {
  // Plain files, served by the Python app. People who run Foretell don't need Node.
  output: 'export',
  trailingSlash: true,
  images: { unoptimized: true },
}

export default nextConfig
